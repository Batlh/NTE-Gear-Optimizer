"""Same-byte hosted probe against supplied ALT or current source, never local UI."""

from pathlib import Path
import hashlib
import json
import os
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT = map(lambda s: Path(s).resolve(), sys.argv[1:3])
FONT = sys.argv[3]
os.chdir(ROOT)
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=FONT)
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools'), str(ROOT / 'ci/phase2d4')]
source = ROOT / 'ci/phase2d5c/selection_windows.py'
raw = source.read_text(encoding='utf-8').split('\nclass Probe(Base):')[0]
raw = raw.replace('build/d5c_selection_windows', (OUT / 'helpers').as_posix())
sys.argv = [str(source), '411x860', FONT]
ns = {'__file__': str(source), '__name__': '_e04_hosted_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Base']
from kivy.metrics import Metrics, sp
from kivy.uix.label import Label
from nte_gear_optimizer_app.ark_types import character_type, selection_warning


class Probe(Base):
    def scenarios(self):
        self.failures = []
        self.samples = []
        yield 0.3
        assert abs(Metrics.fontscale - float(FONT)) < 1e-6
        self.vm.step = 0
        self.vm.choose_character(None)
        self.vm.choose_ark(None)
        self.render()
        states = [
            ('empty', None, None, ''),
            ('character', 'AKANE', None, ''),
            ('ark_no_level', 'AKANE', 'ARK_E8_Q', ''),
            ('ark_80', 'AKANE', 'ARK_E8_Q', '80'),
        ]
        expected = character_type('AKANE', self.character_ark_type_mappings, 'Akane')
        mismatched = next(
            (
                r['ArkID']
                for r in self.vm.catalog['Arks']
                if selection_warning(self.vm.catalog['Arks'], r['ArkID'], expected)
            ),
            None,
        )
        assert mismatched, 'A real mismatching Ark is required by this fixture'
        states.extend(
            [
                ('all_arks', 'AKANE', 'ARK_E8_Q', '80'),
                ('mismatch', 'AKANE', mismatched, '80'),
                ('remove_ark', 'AKANE', None, '80'),
                ('remove_character', None, None, '80'),
            ]
        )
        for case, char, ark, level in states:
            self.vm.choose_character(char)
            self.vm.choose_ark(ark)
            self.vm.ark_level = level
            self.show_all_arks = case in ('all_arks', 'mismatch')
            self.render()
            yield 0.2
            labels = []
            for widget in self.body.walk():
                if not isinstance(widget, Label) or not widget.text:
                    continue
                row = {
                    'text': widget.text,
                    'opacity': widget.opacity,
                    'height': widget.height,
                    'texture': list(widget.texture_size),
                    'font_size': widget.font_size,
                    'bindings': len(widget.get_property_observers('texture_size')),
                }
                labels.append(row)
                if (
                    widget.opacity <= 0
                    or widget.height <= 0
                    or widget.texture_size[1] <= 0
                ):
                    self.failures.append({'case': case, 'hidden': row})
            image = OUT / f'{case}_font_{FONT}.png'
            OUT.mkdir(parents=True, exist_ok=True)
            self.root.export_to_png(str(image))
            self.samples.append(
                {
                    'case': case,
                    'font_requested': FONT,
                    'font_readback': Metrics.fontscale,
                    'sp14': sp(14),
                    'labels': labels,
                    'image': image.name,
                    'image_sha256': hashlib.sha256(image.read_bytes())
                    .hexdigest()
                    .upper(),
                }
            )
        counts = []
        self.vm.choose_character('AKANE')
        self.vm.choose_ark(None)
        self.render()
        yield 0.1
        label = self.ark_values_label
        before = len(label.get_property_observers('texture_size'))
        for i in range(20):
            self.vm.choose_character('AKANE' if i % 2 else None)
            self.render()
            yield 0.02
            counts.append(len(label.get_property_observers('texture_size')))
        if max(counts) > before:
            self.failures.append(
                {
                    'case': 'twenty_character_changes',
                    'initial_bindings': before,
                    'counts': counts,
                }
            )
        result = {
            'source': str(ROOT),
            'test_sha256': hashlib.sha256(Path(__file__).read_bytes())
            .hexdigest()
            .upper(),
            'font_readback': Metrics.fontscale,
            'samples': self.samples,
            'failures': self.failures,
            'binding_counts': counts,
            'status': 'FAIL' if self.failures else 'PASS',
        }
        (OUT / 'RESULT.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        assert not self.failures, self.failures


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
