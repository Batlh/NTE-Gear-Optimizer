"""Real cancellation processor; no Kivy window needed for model tests."""

from types import SimpleNamespace as NS
from nte_gear_optimizer_app.native_touch_cancel import (
    TouchCancellation,
    cancel_kivy_contact,
)


def contact(uid, pointer=0, device='sdl'):
    value = NS(uid=uid, id=pointer, device=device, ud={}, done=0)

    def done():
        value.done += 1

    value.dispatch_done = done
    return value


def test_normal_up_is_unmodified_and_immediate():
    calls = []
    bridge = TouchCancellation(calls.append)
    touch = contact(1)
    bridge.receive(0, 0, 1)
    events = [('begin', touch), ('update', touch), ('end', touch)]
    assert bridge.process(events) == events
    assert not calls and not bridge.contacts and not bridge.pending


def test_cancel_before_native_end_cleans_once_never_releases():
    calls = []
    bridge = TouchCancellation(calls.append)
    touch = contact(1)
    bridge.receive(0, 0, 1)
    assert bridge.process([('begin', touch)]) == [('begin', touch)]
    bridge.receive(3, 0, 1)
    assert bridge.process([]) == []
    assert calls == [touch] and touch.ud['nte.cancelled']
    assert bridge.process([('update', touch), ('end', touch)]) == []
    assert calls == [touch] and touch.done == 1
    assert not bridge.cancelled and not bridge.cleaned and not bridge.contacts


def test_cancel_and_begin_in_same_batch_never_reaches_widgets():
    calls = []
    bridge = TouchCancellation(calls.append)
    touch = contact(1)
    bridge.receive(0, 0, 1)
    bridge.receive(3, 0, 1)
    assert bridge.process([('begin', touch), ('end', touch)]) == []
    assert calls == [touch] and not bridge.contacts


def test_reused_pointer_new_generation_survives_old_cancel():
    bridge = TouchCancellation(lambda t: None)
    old, new = contact(1), contact(2)
    bridge.receive(0, 0, 1)
    bridge.process([('begin', old)])
    bridge.receive(3, 0, 1)
    bridge.receive(0, 0, 2)
    events = [('end', old), ('begin', new), ('end', new)]
    assert bridge.process(events) == events[1:]
    assert 'nte.cancelled' not in new.ud and not bridge.contacts


def test_cancel_does_not_cancel_unrelated_finger_or_mouse():
    calls = []
    bridge = TouchCancellation(calls.append)
    first, second, mouse = contact(1), contact(2, 1), contact('m', device='mouse')
    bridge.receive(0, 0, 1)
    bridge.receive(0, 1, 2)
    bridge.process([('begin', first), ('begin', second)])
    bridge.receive(3, 0, 1)
    events = [
        ('end', first),
        ('update', second),
        ('end', second),
        ('begin', mouse),
        ('end', mouse),
    ]
    assert bridge.process(events) == events[1:]
    assert calls == [first]


def test_central_cleanup_resets_held_button_without_release_and_ends_observation():
    calls = []
    touch = contact(3)
    widget = NS(last_touch=touch, state='down', press_valid=True)
    touch.grab_list = [lambda: widget]
    touch.ungrab = lambda w: calls.append(('ungrab', w))
    console = NS(
        root=NS(
            drag={'touch': touch},
            pending=None,
            cancel=lambda reason: calls.append(('cancel', reason)),
        )
    )
    debug = NS(
        scroll_observer=NS(motion=lambda *a: calls.append(('observer_end', a[1]))),
        finish_route=lambda uid: calls.append(('route', uid)),
        journal=NS(emit=lambda *a, **k: None),
    )
    app = NS(inventory_menu=NS(console=console), debug=debug, active_touches={3, 4})
    event_loop = NS(touches=[touch])
    cancel_kivy_contact(app, event_loop, touch)
    assert (
        widget.state == 'normal'
        and not widget.press_valid
        and widget.last_touch is None
    )
    assert app.active_touches == {4} and event_loop.touches == []
    assert ('cancel', 'ANDROID_ACTION_CANCEL') in calls
    assert ('observer_end', 'end') in calls
    assert ('route', '3') in calls


def test_screen_off_cancel_without_sdl_end_cleans_contacts_and_allows_next_gesture():
    calls = []
    bridge = TouchCancellation(calls.append)
    first, second = contact(10), contact(11, 1)
    bridge.receive(0, 0, 1)
    bridge.receive(0, 1, 2)
    bridge.process([('begin', first), ('begin', second)])
    # Real SCREEN_OFF may have no SDL end; cancellation must still clean now.
    bridge.receive(3, 0, 1)
    bridge.receive(3, 1, 2)
    assert bridge.process([]) == []
    assert calls == [first, second]
    assert first.ud['nte.cancelled'] and second.ud['nte.cancelled']
    new = contact(12)
    bridge.receive(0, 0, 3)
    actual = [
        ('end', first),
        ('end', second),
        ('begin', new),
        ('update', new),
        ('end', new),
    ]
    assert bridge.process(actual) == actual[2:]
    assert new.done == 0 and 'nte.cancelled' not in new.ud
    assert not bridge.contacts and not bridge.pending and not bridge.cancelled
