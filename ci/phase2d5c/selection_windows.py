"""Hosted OS input: live Ark values and explicit new-comparison actions."""

from pathlib import Path
from copy import deepcopy
import json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
sys.path[:0] = [str(root / 'tools'), str(root / 'ci/phase2d4')]
from windows_desktop import prepare_ci_desktop

desktop = prepare_ci_desktop()
size, font = sys.argv[1:]
source = root / 'ci/phase2d2/current_windows.py'
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace('build/d2_current_windows', 'build/d5c_selection_windows')
# Empty means delete, not pasting an empty OS clipboard (which may retain prior text).
raw = raw.replace(
    '    Clipboard.copy(text)',
    '    if not text:\n        return\n    Clipboard.copy(text)',
)
sys.argv = [str(source), size, font]
ns = {'__file__': str(source), '__name__': '_d5c_selection'}
exec(compile(raw, str(source), 'exec'), ns)
Base, out, Window = ns['Probe'], ns['out'], ns['Window']
from nte_gear_optimizer_app import texts as T
from nte_gear_optimizer_app.ark_values_display import ark_values
from nte_gear_optimizer_app.comparison_storage import snapshot
from nte_gear_optimizer_app.game_names import select_language


class Probe(Base):
    def show(self, widget):
        self.scroll.scroll_to(widget, padding=12, animate=False)

    def action_named(self, label):
        yield from self.wait(
            lambda: self.active_debug and label in self.active_debug[1], label
        )
        self.click(self.active_debug[1][label])
        yield 0.2

    def scenarios(self):
        yield 0.3
        for language in ('de', 'en'):
            select_language(language)
            base_catalog = self.vm.catalog
            legacy = next(
                row['ArkID']
                for row in base_catalog['Arks']
                if row.get('DataStatus') == 'V028_UNVERIFIED_FOR_15'
            )
            for case, identifier in (
                ('current_far', 'ARK_FAR_SIDE_OF_THE_MOON'),
                ('current_crime', 'ARK_CRIME_AND_PUNISHMENT'),
                ('current_e8', 'ARK_E8_Q'),
                ('legacy', legacy),
                ('no_ark', None),
                ('synthetic_missing_secondary', 'ARK_E8_Q'),
            ):
                self.vm.catalog = base_catalog
                if case == 'synthetic_missing_secondary':
                    # Delete a value only in this test model, never invent one.
                    self.vm.catalog = deepcopy(base_catalog)
                    next(
                        row
                        for row in self.vm.catalog['Arks']
                        if row['ArkID'] == identifier
                    )['SecondaryValue'] = None
                # Selection is fixture setup; the input and action below use OS events.
                self.vm.choose_character('AKANE')
                self.vm.choose_ark(identifier)
                self.vm.step = 0
                self.render()
                yield 0.15
                field = self.inputs[('level', 'ArkLevel')]
                self.show(field)
                yield 0.1
                before_sequence = max(
                    (event.get('seq', 0) for event in self.debug.trace.events),
                    default=0,
                )
                self.click(field)
                yield from self.wait(
                    lambda: (
                        field.focus
                        and any(
                            event.get('seq', 0) > before_sequence
                            and event['event'] == 'motion_end'
                            for event in self.debug.trace.events
                        )
                    ),
                    'Ark level focused by actual released OS click',
                    3,
                )
                for level in ('80', '1', '79', '', '80,8', '81'):
                    yield from ns['paste'](field, level)
                    yield 0.1
                    assert field.text == level, {
                        'requested': level,
                        'field': field.text,
                        'model': self.vm.ark_level,
                        'label': self.ark_values_label.text,
                    }
                    assert field.focus, (
                        'Live Ark text must not replace the field or close its keyboard'
                    )
                    assert self.ark_values_label.text == ark_values(
                        self.vm.catalog, identifier, level
                    ), {
                        'requested': level,
                        'field': field.text,
                        'model': self.vm.ark_level,
                        'label': self.ark_values_label.text,
                    }
                    if identifier is None:
                        assert (
                            self.ark_values_label.text == ''
                            and self.ark_values_label.height == 0
                        )
                    if case == 'synthetic_missing_secondary' and level == '80':
                        assert self.ark_values_label.text == 'Stufe 80: Grund-ANG 570'
                    if level in ('80,8', '81'):
                        assert field._nte_hint.text, (
                            'Existing field-specific invalid-level hint missing'
                        )
                    self.evidence.append(
                        {
                            'case': 'U01',
                            'ark': identifier,
                            'fixture_case': case,
                            'level': level,
                            'language': language,
                            'text': self.ark_values_label.text,
                            'same_focused_field': True,
                        }
                    )
                    self.root.export_to_png(
                        str(out / f'U01_{case}_{level or "missing"}_{language}.png')
                    )
            self.vm.catalog = base_catalog
        # A real settings action starts with a confirmation after input changes.
        yield from ns['paste'](self.inputs[('level', 'ArkLevel')], '80')
        self.persistence.completed_change()
        original = snapshot(self.vm)
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
            'Settings opened by actual OS release',
            3,
        )
        yield from self.action_named('Neuer Vergleich')
        yield from self.wait(
            lambda: self.active_debug and 'Abbrechen' in self.active_debug[1],
            'New-comparison confirmation',
        )
        self.active_debug[0].export_to_png(str(out / 'new_confirmation.png'))
        yield from self.action_named('Abbrechen')
        assert snapshot(self.vm) == original
        yield from self.action_named('Neuer Vergleich')
        yield from self.action_named('Ohne Speichern neu beginnen')
        yield from self.wait(
            lambda: self.vm.character_id is None and self.vm.ark_id is None,
            'New empty comparison',
        )
        assert (
            self.vm.step == 0
            and self.vm.ark_level == ''
            and self.vm.last_result is None
        )
        assert not self.persistence.store.current.get('inventory_refs')
        self.evidence.append({'case': 'D01_CANCEL_AND_NEW', 'status': 'PASS'})
        self.root.export_to_png(str(out / 'new_empty.png'))
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
            'Settings opened by actual OS release',
            3,
        )
        self.active_debug[0].export_to_png(str(out / 'settings.png'))
        yield from self.action_named('Neuer Vergleich')
        yield from self.wait(
            lambda: self.active_debug is None,
            'Unmodified comparison starts without prompt',
        )
        self.evidence.append({'case': 'D01_NO_CHANGES_NO_QUESTION', 'status': 'PASS'})


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
