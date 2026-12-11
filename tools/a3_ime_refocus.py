"""Real refocus of populated fields; measure product behavior without clearing."""

import os

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a7_refocus_product'
import base64
import json
import time
import traceback
import uuid
import a3_android_common as ui

PKG = 'io.github.batlh.nte_gear_optimizer'
ACTIVITY = PKG + '/org.kivy.android.PythonActivity'
rows = []


def program(ops):
    nonce = uuid.uuid4().hex
    data = base64.b64encode(json.dumps(ops).encode('utf-8')).decode('ascii')
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        ACTIVITY,
        '--es',
        'nte_ci_input_connection_program_b64',
        data,
        '--es',
        'nte_ci_input_connection_nonce',
        nonce,
    )
    for _ in range(15):
        s = ui.fresh()
        r = s.get('input_connection', {})
        if r.get('nonce') == nonce:
            assert 'error_type' not in r, r
            return s
    raise AssertionError('No live IC response')


key = 'current:UniversalPP'


def tap_field():
    rect, s = ui.reach(lambda s: s['inputs'][key]['rect'], lambda s: s['page_scroll'])
    ui.tap(rect, s)
    s = ui.fresh()
    assert s['inputs'][key]['focus']
    return s


def seed_and_refocus():
    # User types a value, leaves it, and returns. No clearing after refocus.
    s = tap_field()
    ui.adb('shell', 'input', 'keyevent', '123')
    for _ in s['inputs'][key]['text']:
        ui.adb('shell', 'input', 'keyevent', '67')
    ui.adb('shell', 'input', 'text', '15')
    ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    assert not s['inputs'][key]['focus']
    assert s['inputs'][key]['text'] == '15'
    tap_field()
    ui.adb('shell', 'input', 'keyevent', '123')
    return program([])


try:
    ui.adb('shell', 'am', 'force-stop', PKG)
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a3_ime_refocus')
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        ACTIVITY,
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
    )
    for _ in range(40):
        time.sleep(1)
        try:
            s = ui.state()
            break
        except AssertionError:
            continue
    else:
        raise AssertionError('App did not start')
    for title, value in [('Leistungstyp', 'DAMAGE'), ('Skalierung', 'ANG')]:
        ui.choose(title, value)
    s = ui.fresh()
    ui.tap(s['next'], s)
    cases = [
        ('refocus_existing_native_mirror', [], '15'),
        (
            'refocus_pasted_crlf_identity',
            [['deleteSurroundingText', 2, 0], ['commitText', '\r\n15']],
            '\r\n15',
        ),
        ('refocus_reverse_selection_only', [['setSelection', 2, 0]], '15'),
        (
            'refocus_insert_at_middle',
            [['setSelection', 1, 1], ['commitText', '.'], ['commitText', '6']],
            '1.65',
        ),
        (
            'refocus_replace_selection',
            [['setSelection', 0, 2], ['commitText', '9']],
            '9',
        ),
        (
            'refocus_replace_composing_region',
            [['setComposingRegion', 1, 2], ['commitText', '7']],
            '17',
        ),
        ('refocus_append_digit', [['commitText', '6']], '156'),
        (
            'refocus_append_composing_decimal',
            [['setComposingText', '.'], ['finishComposingText'], ['commitText', '6']],
            '15.6',
        ),
        ('refocus_delete_existing_digit', [['deleteSurroundingText', 1, 0]], '1'),
        (
            'refocus_replace_existing_value',
            [['deleteSurroundingText', 2, 0], ['commitText', '9']],
            '9',
        ),
        (
            'refocus_replace_provisional_dot',
            [
                ['setComposingText', '.'],
                ['setComposingText', '-'],
                ['finishComposingText'],
            ],
            '15-',
        ),
    ]
    for name, ops, expected in cases:
        before = seed_and_refocus()
        after = program(ops)
        visible = after['inputs'][key]['text']
        native = after['input_connection']['native_state']
        from nte_gear_optimizer_app.native_numeric_mirror import python_index

        actual = after['inputs'][key]
        cursor_ok = actual['cursor_index'] == python_index(
            native['text'], native['selectionEnd']
        )
        lo, hi = sorted(
            (
                python_index(native['text'], native['selectionStart']),
                python_index(native['text'], native['selectionEnd']),
            )
        )
        selected = native['text'][lo:hi]
        cursor_ok = cursor_ok and actual['selection_text'] == selected
        rows.append(
            {
                'case': name,
                'operations': ops,
                'expected': expected,
                'before_visible': before['inputs'][key],
                'before_native': before['input_connection']['native_state'],
                'actual_visible': visible,
                'actual_native': native,
                'visible_status': 'PASS' if visible == expected else 'FAIL',
                'cursor_status': 'PASS' if cursor_ok else 'FAIL',
                'native_mirror_status': 'PASS' if native['text'] == visible else 'FAIL',
            }
        )
        ui.adb('shell', 'input', 'keyevent', '66')
    # Selection is made by actual surface touches, not by the CI endpoint.
    before = seed_and_refocus()
    rect, state = ui.reach(
        lambda state: state['inputs'][key]['rect'], lambda state: state['page_scroll']
    )
    ui.tap(rect, state)
    ui.tap(rect, state)
    selected_state = ui.fresh()
    assert selected_state['inputs'][key]['selection_text'] == '15', selected_state[
        'inputs'
    ][key]
    native_selected = program([])
    selected_native = native_selected['input_connection']['native_state']
    assert sorted(
        (selected_native['selectionStart'], selected_native['selectionEnd'])
    ) == [0, 2], selected_native
    after = program([['commitText', '9']])
    native = after['input_connection']['native_state']
    visible = after['inputs'][key]['text']
    rows.append(
        {
            'case': 'kivy_touch_selection_then_native_replace',
            'expected': '9',
            'before_visible': native_selected['inputs'][key],
            'before_native': selected_native,
            'actual_visible': visible,
            'actual_native': native,
            'visible_status': 'PASS' if visible == '9' else 'FAIL',
            'native_mirror_status': 'PASS' if native['text'] == visible else 'FAIL',
            'cursor_status': 'PASS'
            if after['inputs'][key]['cursor_index'] == native['selectionEnd']
            and not after['inputs'][key]['selection_text']
            else 'FAIL',
        }
    )
    status = (
        'PASS'
        if all(
            r['visible_status']
            == r['native_mirror_status']
            == r['cursor_status']
            == 'PASS'
            for r in rows
        )
        else 'PRODUCT_FAILURE_REPRODUCED'
    )
    result = {
        'status': status,
        'cases': rows,
        'samsung_event_order': 'UNVERIFIED',
        'scope': 'Real populated-field refocus and live InputConnection; product failures retained, not accepted as normal',
    }
except Exception:
    result = {
        'status': 'PROBE_ERROR',
        'failure': traceback.format_exc(),
        'completed': rows,
    }
finally:
    for i, name in enumerate(
        ui.adb(
            'shell', 'run-as', PKG, 'find', 'files', '-name', 'events_*.jsonl'
        ).splitlines()
    ):
        if name.startswith('files/') and name.endswith('.jsonl') and '..' not in name:
            (ui.out / f'journal_{i}.jsonl').write_text(
                ui.adb('shell', 'run-as', PKG, 'cat', name),
                encoding='utf-8',
                newline='\n',
            )
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
# Baseline diagnosis must preserve all cases and allow separate matrix to run.
# PRODUCT_FAILURE_REPRODUCED is explicitly NOT a passing product gate.
assert result['status'] != 'PROBE_ERROR', result

if os.environ.get('NTE_EXPECT_REFOCUS_PASS') == '1':
    assert result['status'] == 'PASS', result
