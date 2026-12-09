import pytest
from nte_gear_optimizer_app.back_navigation import back_action


@pytest.mark.parametrize('step', range(4))
def test_keyboard_before_dialog_before_step_and_default_only_at_first_page(step):
    assert back_action(True, True, step) == 'KEYBOARD'
    assert back_action(False, True, step) == 'DIALOG'
    assert back_action(False, False, step) == (
        'PREVIOUS_STEP' if step else 'ANDROID_DEFAULT'
    )


def test_dialog_back_uses_existing_cancel_not_confirm_and_retains_parent_route():
    from nte_gear_optimizer_app.back_navigation import dialog_cancel_label

    assert dialog_cancel_label({'Fortfahren', 'Abbrechen'}) == 'Abbrechen'
    assert dialog_cancel_label({'Protokoll leeren', 'Zurück'}) == 'Zurück'
    assert dialog_cancel_label({'Schließen'}) == 'Schließen'
    assert dialog_cancel_label({'Fortfahren'}) is None
