"""Foreground-only, session-only window flag. Never a system setting."""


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
            self.request(False)

    def request(self, enabled):
        if not self.available:
            return False
        self.requested = bool(enabled) and self.foreground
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
                self.emit('screen_awake_applied', enabled=wanted, generation=generation)
            except Exception as error:
                self.applied = None
                self.status = 'UNVERIFIED_WINDOW_FLAG'
                self.emit('screen_awake_error', reason=type(error).__name__)

        self.enqueue(apply)
        return True

    def pause(self):
        self.foreground = False
        self.request(False)

    def resume(self):
        self.foreground = True
        self.request(False)

    def snapshot(self):
        return {
            'available': self.available,
            'requested': self.requested,
            'applied': self.applied,
            'status': self.status,
            'scope': 'Session-only foreground window flag; restart and pause turn it off.',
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
