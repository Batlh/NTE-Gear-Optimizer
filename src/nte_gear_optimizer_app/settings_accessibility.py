"""Android semantic gear target. No extra drawing or ordinary touch capture."""


def install(app, window, clock, platform):
    if platform == 'win':
        from .settings_accessibility_windows import install as install_windows

        return install_windows(app, window, clock)
    if platform != 'android':
        return None
    from android.runnable import run_on_ui_thread
    from jnius import autoclass, PythonJavaClass, java_method

    class OpenSettings(PythonJavaClass):
        __javainterfaces__ = ['java/lang/Runnable']
        __javacontext__ = 'app'

        @java_method('()V')
        def run(self):
            clock.schedule_once(lambda _: app.settings_menu.menu(), 0)

    callback = OpenSettings()
    bridge = {'callback': callback, 'view': None, 'status': 'PENDING'}

    @run_on_ui_thread
    def update(bounds):
        try:
            if bridge['view'] is None:
                activity = autoclass('org.kivy.android.PythonActivity').mActivity
                target = autoclass(
                    'io.github.batlh.nte_gear_optimizer.NteAccessibilityTarget'
                )
                bridge['view'] = target(activity, callback)
            bridge['view'].bounds(*bounds)
            bridge['status'] = 'REGISTERED_ANDROID_SEMANTIC_TARGET'
        except Exception as error:
            bridge['status'] = 'UNVERIFIED_' + type(error).__name__
            app.debug.journal.emit('settings_accessibility_error', reason=str(error))

    def geometry(*_):
        w = app.settings_button
        x, y = w.to_window(*w.pos)
        update(tuple(map(float, (x, y, w.width, w.height, *window.size))))

    app.settings_button.bind(pos=geometry, size=geometry)
    clock.schedule_once(geometry, 0)
    return bridge
