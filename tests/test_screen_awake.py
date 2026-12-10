from nte_gear_optimizer_app.screen_awake import ScreenAwake


def test_flag_is_ui_queued_off_by_default_and_stale_enable_cannot_survive_pause():
    queued, values, events = [], [], []
    c = ScreenAwake(
        True, queued.append, values.append, lambda *a, **k: events.append((a, k))
    )
    assert values == [] and not c.requested
    queued.pop(0)()
    assert values == [False]
    c.request(True)
    assert values == [False] and c.status == 'PENDING_UI_THREAD'
    c.pause()
    for callback in queued:
        callback()
    queued.clear()
    assert values == [False, False] and c.requested
    c.resume()
    queued.pop(0)()
    assert values[-1] is True and c.requested and c.applied
    c.request(True)
    queued.pop(0)()
    assert c.applied is True
    c.request(False)
    queued.pop(0)()
    assert c.applied is False


def test_unavailable_never_calls_android_or_persists_and_errors_are_visible():
    c = ScreenAwake(False, None, None, lambda *a, **k: None)
    assert not c.request(True) and not c.snapshot()['available']
    c.pause()
    c.resume()
    queued = []

    def fail(value):
        raise RuntimeError('No window')

    c = ScreenAwake(True, queued.append, fail, lambda *a, **k: None)
    queued.pop(0)()
    assert c.status == 'UNVERIFIED_WINDOW_FLAG' and c.applied is None


def test_preference_survives_background_and_effect_is_restored_only_on_resume():
    queued, values = [], []
    c = ScreenAwake(True, queued.append, values.append, lambda *a, **k: None)
    queued.pop(0)()
    c.request(True)
    assert c.label() == 'wird eingeschaltet …'
    queued.pop(0)()
    assert c.label() == 'AN' and values[-1] is True
    c.pause()
    queued.pop(0)()
    assert c.requested and c.applied is False and c.label() == 'AUS im Hintergrund'
    c.resume()
    assert c.label() == 'wird eingeschaltet …'
    queued.pop(0)()
    assert c.applied and c.label() == 'AN'
    c.request(False)
    queued.pop(0)()
    assert not c.requested and not c.applied and c.label() == 'AUS'


def test_out_of_order_ui_callbacks_cannot_reenable_after_explicit_off():
    queued, values = [], []
    c = ScreenAwake(True, queued.append, values.append, lambda *a, **k: None)
    c.request(True)
    c.pause()
    c.resume()
    c.request(False)
    for callback in reversed(queued):
        callback()
    assert values == [False] and not c.applied and not c.requested


def test_new_session_starts_off_and_window_error_never_displays_on():
    queued = []

    def fail(value):
        raise RuntimeError('No window')

    c = ScreenAwake(True, queued.append, fail, lambda *a, **k: None)
    c.request(True)
    for callback in queued:
        callback()
    assert c.applied is None and c.label() == 'Wirkung ungeprüft'
    fresh_values = []
    fresh = ScreenAwake(
        True, lambda callback: callback(), fresh_values.append, lambda *a, **k: None
    )
    assert not fresh.requested and fresh_values == [False]
