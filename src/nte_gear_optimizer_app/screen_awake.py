"""Foreground-only Android window effect; persistence belongs to settings."""


class ScreenAwake:
    def __init__(self, available, enqueue, set_flag, emit):
        self.available = available
        self.enqueue, self.set_flag, self.emit = enqueue, set_flag, emit
        self.requested = False
        self.foreground = True
        self.applied = None
        self.generation = 0
        self.status = 'OFF' if available else 'UNAVAILABLE_DESKTOP_OR_NORMAL_BUILD'
        if available:
            self._schedule()

    def _schedule(self):
        if not self.available:
            return False
        self.generation += 1
        generation = self.generation
        self.status = 'PENDING_UI_THREAD'

        def apply():
            if generation != self.generation:
                return
            wanted = self.requested and self.foreground
            try:
                self.set_flag(wanted)
                self.applied = wanted
                self.status = 'ON' if wanted else 'OFF'
                self.emit(
                    'screen_awake_applied',
                    enabled=wanted,
                    requested=self.requested,
                    foreground=self.foreground,
                    generation=generation,
                )
            except Exception as error:
                self.applied = None
                self.status = 'UNVERIFIED_WINDOW_FLAG'
                self.emit('screen_awake_error', reason=type(error).__name__)

        self.enqueue(apply)
        return True

    def request(self, enabled):
        if not self.available:
            return False
        self.requested = bool(enabled)
        return self._schedule()

    def pause(self):
        self.foreground = False
        self._schedule()

    def resume(self):
        self.foreground = True
        self._schedule()

    def label(self):
        if not self.available:
            return 'nicht verfügbar'
        if self.status == 'PENDING_UI_THREAD':
            return (
                'wird eingeschaltet …'
                if self.requested and self.foreground
                else 'wird ausgeschaltet …'
            )
        if self.applied is None:
            return 'Wirkung ungeprüft'
        if self.applied:
            return 'AN'
        return 'AUS im Hintergrund' if self.requested and not self.foreground else 'AUS'

    def snapshot(self):
        return {
            'available': self.available,
            'requested': self.requested,
            'foreground': self.foreground,
            'applied': self.applied,
            'status': self.status,
            'label': self.label(),
            'scope': 'App setting, default off for a new installation. Native flag off in background and restored on resume. Settings controller restores saved preference after restart.',
        }


def android_screen_awake(available, emit):
    if not available:
        return ScreenAwake(False, None, None, emit)
    from android.runnable import run_on_ui_thread
    from jnius import autoclass

    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    flag = autoclass('android.view.WindowManager$LayoutParams').FLAG_KEEP_SCREEN_ON

    @run_on_ui_thread
    def enqueue(callback):
        callback()

    def set_flag(enabled):
        window = activity.getWindow()
        if enabled:
            window.addFlags(flag)
        else:
            window.clearFlags(flag)

    return ScreenAwake(True, enqueue, set_flag, emit)
