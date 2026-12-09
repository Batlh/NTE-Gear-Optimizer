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
    assert values == [False, False] and not c.requested
    c.resume()
    queued.pop(0)()
    assert values[-1] is False and not c.requested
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
