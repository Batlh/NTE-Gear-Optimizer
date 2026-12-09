"""Back consumes only the topmost active UI layer; no calculation gates."""


def back_action(keyboard_open, dialog_open, step):
    if keyboard_open:
        return 'KEYBOARD'
    if dialog_open:
        return 'DIALOG'
    if step > 0:
        return 'PREVIOUS_STEP'
    return 'ANDROID_DEFAULT'
