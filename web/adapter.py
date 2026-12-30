"""Thin transport adapter: existing, unmodified application ViewModel."""

import json
from nte_gear_optimizer_app.game_names import display_name
from nte_gear_optimizer_app.ark_values_display import ark_values
from nte_gear_optimizer_app.viewmodel import (
    ComparisonViewModel,
    numeric_hint,
    normalize_field,
    ark_level_hint,
)
from nte_gear_optimizer_app.legacy_reference import (
    load_extended_catalog,
    ark_display_name,
)
from nte_gear_optimizer_app import texts as T

vm = ComparisonViewModel(catalog=load_extended_catalog())


def normalized(group, field, value):
    try:
        return normalize_field(
            group, 'WhitePanelBase' if field == 'white_panel_base' else field, value
        )
    except ValueError:
        return None


def state():
    from nte_gear_optimizer_app.guide_table_model import table_model

    compact = vm.compact_display() if vm.last_result else ''
    before, marker, after = compact.partition('\n\nGuide\n')
    if marker:
        _, separator, hints = after.partition('\n\n' + T.HINTS + '\n')
        compact = before + (separator + hints if separator else '')
    return {
        'step': vm.step,
        'character_id': vm.character_id,
        'ark_id': vm.ark_id,
        'profile_id': vm.profile_id,
        'branch_id': vm.branch_id,
        'ark_level': vm.ark_level,
        'white_panel_base': vm.white_panel_base,
        'current': vm.current,
        'x': vm.item_x,
        'y': vm.item_y,
        'profile': vm.profile(),
        'fields': vm.fields(),
        'groups': vm.groups(),
        'part_groups': vm.groups(parts=True),
        'profiles': vm.profiles(),
        'branches': vm.branches(),
        'characters': [
            {
                **r,
                'CharacterName': display_name(
                    'CHARACTER',
                    r['CharacterID'],
                    r['CharacterName'],
                    catalog=vm.catalog,
                ),
            }
            for r in vm.catalog['Characters']
        ],
        'arks': vm.catalog['Arks'],
        'ark_labels': {r['ArkID']: ark_display_name(r) for r in vm.catalog['Arks']},
        'ark_summary': vm.ark_summary(),
        'ark_values': ark_values(vm.catalog, vm.ark_id, vm.ark_level),
        'needs_white_base': vm.needs_white_base(),
        'compact': compact,
        'guide_table': table_model(vm.catalog, vm.character_id, vm.profile_id),
        'details': vm.details_display(show_all=True) if vm.last_result else [],
        'result': vm.last_result,
        'normalized': {
            **{
                group: {
                    field: normalized(group, field, value)
                    for field, value in values.items()
                }
                for group, values in [
                    ('current', vm.current),
                    ('x', vm.item_x),
                    ('y', vm.item_y),
                    ('white', {'white_panel_base': vm.white_panel_base}),
                ]
            },
            'level': {
                'ark_level': str(int(vm.ark_level.strip()))
                if vm.ark_level.strip() and not ark_level_hint(vm.ark_level)
                else None
            },
        },
        'hints': {
            **{
                group: {
                    field: numeric_hint(value, group=group, field=field)
                    for field, value in values.items()
                }
                for group, values in [
                    ('current', vm.current),
                    ('x', vm.item_x),
                    ('y', vm.item_y),
                ]
            },
            'level': {'ark_level': ark_level_hint(vm.ark_level)},
            'white': {
                'white_panel_base': numeric_hint(
                    vm.white_panel_base, group='white', field='WhitePanelBase'
                )
            },
        },
        'texts': {
            key: value
            for key, value in vars(T).items()
            if key.isupper() and isinstance(value, (str, dict, list, tuple))
        },
    }


def dispatch(raw):
    message = json.loads(raw)
    op = message['op']
    if op == 'choose':
        methods = {
            'character': vm.choose_character,
            'ark': vm.choose_ark,
            'profile': vm.choose_profile,
            'branch': vm.choose_branch,
        }
        methods[message['field']](message.get('value'))
    elif op == 'override':
        if message['field'] not in (
            'ProfileType',
            'ScalingStat',
            'CritEligible',
            'BreakEligible',
            'CycleType',
        ):
            raise ValueError('Unknown profile field')
        vm.set_override(message['field'], message['value'])
    elif op == 'value':
        vm.set_value(message['group'], message['field'], message['value'])
    elif op == 'property':
        if message['field'] not in ('ark_level', 'white_panel_base'):
            raise ValueError('Unknown input field')
        setattr(vm, message['field'], message['value'])
    elif op == 'zero':
        vm.zero_group(message['group'], parts=message.get('parts', False))
    elif op == 'next':
        vm.next()
        if vm.step == 3:
            vm.calculate()
    elif op == 'back':
        vm.back()
    elif op == 'calculate':
        vm.calculate()
    elif op != 'state':
        raise ValueError('Unknown worker operation')
    return json.dumps(state(), ensure_ascii=False, default=str)
