"""CI-only real Android InputConnection calls on the already focused editor."""

import os

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a7_input_connection_android'
import base64
import json
import time
import traceback
import uuid
import a3_android_common as ui

PKG = 'io.github.batlh.nte_gear_optimizer'
ACTIVITY = PKG + '/org.kivy.android.PythonActivity'
rows = []
result = {'status': 'PENDING'}


def program(ops):
    nonce = uuid.uuid4().hex
    payload = base64.b64encode(json.dumps(ops).encode('utf-8')).decode('ascii')
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        ACTIVITY,
        '--es',
        'nte_ci_input_connection_program_b64',
        payload,
        '--es',
        'nte_ci_input_connection_nonce',
        nonce,
    )
    for _ in range(15):
        s = ui.fresh()
        r = s.get('input_connection', {})
        if r.get('nonce') == nonce:
            assert 'error_type' not in r, r
            assert 'native_state' in r, r
            return s
    raise AssertionError('No result from existing real InputConnection')


def focus(key):
    rect, s = ui.reach(lambda s: s['inputs'][key]['rect'], lambda s: s['page_scroll'])
    ui.tap(rect, s)
    s = ui.fresh()
    assert s['inputs'][key]['focus'], (key, s['inputs'][key])
    # A newly focused SDL Editable can be empty while Kivy retains text.
    # Clear through real editor keystrokes as well, never widget assignment.
    ui.adb('shell', 'input', 'keyevent', '123')
    program([['finishComposingText'], ['deleteSurroundingText', 10000, 10000]])
    s = ui.fresh()
    ui.adb('shell', 'input', 'keyevent', '123')
    for _ in s['inputs'][key]['text']:
        ui.adb('shell', 'input', 'keyevent', '67')
    s = program([])
    assert s['inputs'][key]['text'] == '', (key, s['inputs'][key])
    assert s['input_connection']['native_state']['text'] == '', s['input_connection']
    return s


try:
    ui.adb('shell', 'am', 'force-stop', PKG)
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a7_input_connection_android')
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
    for title, value in [
        ('Leistungstyp', 'DAMAGE'),
        ('Skalierung', 'ANG'),
        ('Krit möglich?', 'TRUE'),
        ('Bruch relevant?', 'TRUE'),
        ('Zyklusreaktion', 'BLOSSOM'),
    ]:
        ui.choose(title, value)
    # ArkLevel is a separate integer field, not one of the 42 decimal fields.
    for raw, expected_hint in (
        ('80', ''),
        ('-15', 'Wert kann nicht negativ sein'),
        ('', ''),
    ):
        key = 'level:ArkLevel'
        focus(key)
        s = program([['commitText', raw]]) if raw else ui.fresh()
        data = s['inputs'][key]
        assert data['text'] == raw and data['hint'] == expected_hint, (key, raw, data)
        rows.append(
            {
                'case': 'ark_level_integer_domain',
                'field': key,
                'raw': raw,
                'expected_hint': expected_hint,
                'actual': data,
                'status': 'PASS',
            }
        )
        ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    ui.tap(s['next'], s)
    s = focus('current:UniversalPP')
    # Android composing semantics: committing the provisional dot requires
    # finishComposingText (or a commit containing it). These legal sequences
    # do NOT assert that Samsung actually sent them; raw device trace is needed.
    sequences = [
        (
            'provisional_dot_immediate_digit',
            [
                ['commitText', '1'],
                ['setComposingText', '.'],
                ['finishComposingText'],
                ['commitText', '5'],
            ],
            '1.5',
        ),
        (
            'provisional_dot_replaced_minus',
            [
                ['setComposingText', '.'],
                ['setComposingText', '-'],
                ['finishComposingText'],
                ['commitText', '5'],
            ],
            '-5',
        ),
    ]
    for name, ops, expected in sequences:
        focus('current:UniversalPP')
        s = program(ops)
        assert s['inputs']['current:UniversalPP']['text'] == expected, (name, s)
        rows.append(
            {
                'case': name,
                'operations': ops,
                'expected': expected,
                'actual': s['inputs']['current:UniversalPP'],
                'native': s['input_connection'],
                'status': 'PASS',
            }
        )
    focus('current:UniversalPP')
    first = program([['commitText', '1'], ['setComposingText', '.']])
    assert first['inputs']['current:UniversalPP']['text'] == '1.'
    time.sleep(0.35)
    s = program([['finishComposingText'], ['commitText', '5']])
    assert s['inputs']['current:UniversalPP']['text'] == '1.5'
    rows.append(
        {
            'case': 'provisional_dot_pause_then_commit',
            'native': s['input_connection'],
            'actual': '1.5',
            'status': 'PASS',
        }
    )
    # Negative control: Android commitText replaces an un-finished composing
    # dot. Preserving it blindly would corrupt legitimate IME replacements.
    focus('current:UniversalPP')
    s = program([['commitText', '1'], ['setComposingText', '.'], ['commitText', '5']])
    assert s['inputs']['current:UniversalPP']['text'] == '15'
    rows.append(
        {
            'case': 'android_composition_replacement_control',
            'expected': '15',
            'actual': s['inputs']['current:UniversalPP'],
            'native': s['input_connection'],
            'status': 'PASS',
            'samsung_sequence': 'UNVERIFIED',
        }
    )
    ui.adb('shell', 'input', 'keyevent', '66')

    from nte_gear_optimizer_app.numeric_domains import SIGN_DOMAINS

    tested = set()
    # Real rendered fields in all three performance modes. No model/widget
    # assignment is used to supply a passing numeric value.
    for kind in ('DAMAGE', 'HEAL', 'SHIELD'):
        if kind != 'DAMAGE':
            s = ui.fresh()
            ui.tap(s['back'], s)
            ui.choose('Leistungstyp', kind)
            s = ui.fresh()
            ui.tap(s['next'], s)
        for step in (1, 2):
            s = ui.fresh()
            assert s['step'] == step
            if step == 2:
                for key, raw in [
                    ('x:ScalingPercentPP', '0'),
                    ('y:ScalingPercentPP', '10'),
                ]:
                    focus(key)
                    program([['commitText', raw]])
                    ui.adb('shell', 'input', 'keyevent', '66')
            s = ui.fresh()
            keys = list(s['inputs'])
            for key in keys:
                group, field = key.split(':')
                if (
                    group in ('white', 'level')
                    or (group, field) not in SIGN_DOMAINS
                    or key in tested
                ):
                    continue
                rule = SIGN_DOMAINS[(group, field)]['negative']
                for raw in ('1.5', '-15', ''):
                    focus(key)
                    s = program([['commitText', raw]]) if raw else ui.fresh()
                    data = s['inputs'][key]
                    assert data['text'] == raw, (key, raw, data)
                    if raw == '-15':
                        hint = (
                            'Wert kann nicht negativ sein'
                            if rule == 'NO'
                            else 'Vorzeichen ungeprüft'
                        )
                        assert data['hint'] == hint, (key, data, rule)
                    elif not raw:
                        assert data['hint'] == '', (key, data)
                    rows.append(
                        {
                            'case': 'sign_domain',
                            'field': key,
                            'raw': raw,
                            'policy': rule,
                            'actual': data,
                            'status': 'PASS',
                        }
                    )
                tested.add(key)
                ui.adb('shell', 'input', 'keyevent', '66')
            if step == 1:
                s = ui.fresh()
                ui.tap(s['next'], s)
        if kind == 'DAMAGE':
            for key, raw in [('x:ScalingPercentPP', '0'), ('y:ScalingPercentPP', '10')]:
                focus(key)
                program([['commitText', raw]])
                ui.adb('shell', 'input', 'keyevent', '66')
            key = 'white:WhitePanelBase'
            for raw in ('1.5', '-15', ''):
                focus(key)
                s = program([['commitText', raw]]) if raw else ui.fresh()
                data = s['inputs'][key]
                assert data['text'] == raw, (key, raw, data)
                if raw == '-15':
                    assert data['hint'] == 'Wert kann nicht negativ sein', data
                elif not raw:
                    assert data['hint'] == '', data
                rows.append(
                    {
                        'case': 'sign_domain',
                        'field': key,
                        'raw': raw,
                        'policy': 'NO',
                        'actual': data,
                        'status': 'PASS',
                    }
                )
            tested.add(key)
            ui.adb('shell', 'input', 'keyevent', '66')
        s = ui.fresh()
        ui.tap(s['back'], s)
    expected = {':'.join(k) for k in SIGN_DOMAINS if k[0] != 'level'}
    assert tested == expected, {
        'missing': sorted(expected - tested),
        'extra': sorted(tested - expected),
    }
    result = {
        'status': 'PASS',
        'cases': rows,
        'fields': sorted(tested),
        'scope': 'Existing actual InputConnection; Samsung event order remains UNVERIFIED until device report',
    }
except Exception:
    result = {'status': 'FAIL', 'failure': traceback.format_exc(), 'completed': rows}
finally:
    # Preserve full raw app-owned journal (including IME + SDL) for analysis.
    listing = ui.adb('shell', 'run-as', PKG, 'find', 'files', '-name', 'events_*.jsonl')
    for index, name in enumerate(listing.splitlines()):
        if name.startswith('files/') and name.endswith('.jsonl') and '..' not in name:
            (ui.out / f'journal_{index}.jsonl').write_text(
                ui.adb('shell', 'run-as', PKG, 'cat', name),
                encoding='utf-8',
                newline='\n',
            )
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
assert result['status'] == 'PASS', result
