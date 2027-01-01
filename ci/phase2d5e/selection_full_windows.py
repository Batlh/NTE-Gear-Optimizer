"""Hosted E04 transitions and live typing, supplementing the fixed-state probe."""

from pathlib import Path
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path(__file__).with_name('selection_windows.py')
raw = source.read_text(encoding='utf-8').split('\nclass Probe(Base):')[0]
ns = {'__file__': str(source), '__name__': '_e04_transition_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Base']
ROOT = ns['ROOT']
OUT = ns['OUT']
FONT = ns['FONT']
Label = ns['Label']
Metrics = ns['Metrics']
Window = ns['ns']['Window']
paste = ns['ns']['ns']['paste']
from nte_gear_optimizer_app.ark_values_display import ark_values
from nte_gear_optimizer_app.game_names import select_language


class Probe(Base):
    def observe(self, case):
        measured = []
        for widget in self.body.walk():
            if not isinstance(widget, Label) or not widget.text:
                continue
            measured.append(
                {
                    'text': widget.text,
                    'opacity': widget.opacity,
                    'height': widget.height,
                    'width': widget.width,
                    'font_size': widget.font_size,
                    'text_size': list(widget.text_size),
                    'texture': list(widget.texture_size),
                    'pos': list(widget.pos),
                }
            )
            if widget.opacity <= 0 or widget.height <= 0 or widget.texture_size[1] <= 0:
                self.failures.append({'case': case, 'hidden': measured[-1]})
            if widget.text == 'Alte Daten ansehen (ungeprüft)' and (
                widget.texture_size[0] > widget.width
                or widget.texture_size[1] > widget.height
            ):
                self.failures.append({'case': case, 'clipped_control': measured[-1]})
        self.samples.append(
            {
                'case': case,
                'step': self.vm.step,
                'labels': measured,
                'font_readback': Metrics.fontscale,
            }
        )
        image = OUT / f'{case}_font_{FONT}.png'
        self.root.export_to_png(str(image))
        self.samples[-1]['image'] = str(image)
        self.samples[-1]['image_sha256'] = (
            hashlib.sha256(image.read_bytes()).hexdigest().upper()
        )

    def scenarios(self):
        OUT.mkdir(parents=True, exist_ok=True)
        self.failures = []
        self.samples = []
        yield 0.3
        self.vm.choose_character('AKANE')
        self.vm.choose_ark('ARK_FAR_SIDE_OF_THE_MOON')
        profiles = self.vm.profiles()
        if profiles:
            self.vm.choose_profile(profiles[0]['BuildProfileID'])
        self.vm.step = 0
        self.render()
        yield 0.2
        for text in ('1', '80', '1', '80'):
            field = self.inputs[('level', 'ArkLevel')]
            self.scroll.scroll_to(field, padding=12, animate=False)
            yield 0.1
            self.click(field)
            yield from self.wait(lambda: field.focus, 'Actual Ark-level input focus')
            yield from paste(field, text)
            yield from self.wait(
                lambda: (
                    self.ark_values_label.text
                    == ark_values(self.vm.catalog, self.vm.ark_id, self.vm.ark_level)
                ),
                'Ark values update while typing',
            )
            assert self.vm.ark_level == text
            assert self.ark_values_label.height >= self.ark_values_label.texture_size[1]
            self.observe('live_' + text + '_' + str(len(self.samples)))
        field.focus = False
        for width in (320, 411):
            Window.size = (width, 860)
            yield 0.3
            assert self.ark_values_label.height >= self.ark_values_label.texture_size[1]
            self.observe('width_' + str(width))
        for language in ('en', 'de'):
            select_language(language)
            self.render()
            yield 0.2
            self.observe('language_' + language)
        self.persistence.completed_change()
        self.persistence.flush()
        yield from self.wait(
            lambda: all(f.done() for f in self.persistence.futures),
            'Fixture autosave completed',
        )
        saved = self.persistence.store.save_named(self.vm, 'Synthetic E04 transition')
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Neuer Vergleich')
        yield from self.wait(
            lambda: self.vm.character_id is None and self.vm.step == 0,
            'New comparison transition',
        )
        yield 0.2
        self.observe('new_comparison')
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Gespeicherte Vergleiche')
        yield from self.wait(
            lambda: (
                self.active_selector is not None
                and hasattr(self.active_selector[2], 'rendered_rows')
            ),
            'Saved comparison selector fully promoted',
        )
        selector = self.active_selector[2]
        identifier = saved['id']
        yield from self.wait(
            lambda: any(r[0] == identifier for r in selector.rendered_rows()),
            'Saved fixture row attached',
        )
        widget = next(r[2] for r in selector.rendered_rows() if r[0] == identifier)
        self.click(widget)
        yield 0.2
        yield from self.action('Laden')
        yield from self.wait(
            lambda: self.vm.character_id == 'AKANE', 'Actual saved comparison load'
        )
        yield 0.2
        self.observe('loaded_comparison')
        for step in (1, 2, 3):
            self.click(self.next_button)
            yield from self.wait(
                lambda: self.vm.step == step, 'Actual next-step button'
            )
            yield 0.3
            self.observe('step_' + str(step))
        for step in (2, 1, 0):
            self.click(self.back_button)
            yield from self.wait(
                lambda: self.vm.step == step, 'Actual previous-step button'
            )
            yield 0.2
            self.observe('back_' + str(step))
        result = {
            'source': str(ROOT),
            'test_sha256': hashlib.sha256(Path(__file__).read_bytes())
            .hexdigest()
            .upper(),
            'font_readback': Metrics.fontscale,
            'samples': self.samples,
            'failures': self.failures,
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
