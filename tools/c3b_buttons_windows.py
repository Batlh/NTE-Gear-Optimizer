"""CI-only density/font-scale button geometry and real touch target check."""

import json, os, sys
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
scale = float(os.environ['NTE_C3B_FONT_SCALE'])
assert scale in (1.0, 1.3)
os.environ['KIVY_METRICS_DENSITY'] = '2.625'
os.environ['KIVY_DPI'] = '420'
os.environ['KIVY_METRICS_FONTSCALE'] = str(scale)
sys.argv = [__file__, 'prepare']
source = Path(__file__).with_name('c2_inventory_windows.py')
prefix = source.read_text(encoding='utf-8').split('\napp = InventoryProbe()')[0]
prefix = prefix.replace(
    'build/c2_inventory_windows', 'build/c3b_buttons_windows_' + str(scale)
).replace('Phase 2C-2b (CI source test)', 'Phase 2C-3b (CI source test)')
ns = {'__file__': str(source), '__name__': '_c3b_native_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
from kivy.core.window import Window
from kivy.metrics import Metrics
from kivy.uix.button import Button

Parent, out = ns['InventoryProbe'], ns['out']


class ButtonProbe(Parent):
    def click(self, widget):
        # Keep the requested full-size mobile layout, but place each actual
        # OS target on the hosted monitor. SetCursorPos otherwise clamps at
        # the monitor edge when the tall window extends below the desktop.
        from kivy.clock import Clock

        x, y = widget.to_window(widget.center_x, widget.center_y)
        Window.left = round(450 - x)
        Window.top = round(400 - (Window.height - y))
        Clock.schedule_once(lambda _: super(ButtonProbe, self).click(widget), 0.2)

    def scenarios(self):
        Window.size = (1080, 2210)
        yield 1
        assert (
            abs(Metrics.density - 2.625) < 0.001
            and abs(Metrics.fontscale - scale) < 0.001
        )
        yield from self.choose('Charakter', 'ADLER')
        yield from self.choose('Leistungstyp', 'DAMAGE')
        yield from self.choose('Skalierung', 'ANG')
        self.click(self.next_button)
        yield from self.wait(lambda: self.vm.step == 1, 'Step2 not shown')
        self.click(self.next_button)
        yield from self.wait(lambda: self.vm.step == 2, 'Step3 not shown')
        self.scroll.scroll_y = 1
        yield 0.8
        self.capture_view(out, 'buttons_1080x2210_font_' + str(scale))
        layouts = {}
        for key, w in self.inventory_buttons.items():
            w.texture_update()
            assert w.texture_size[0] <= w.width and w.texture_size[1] <= w.height, (
                key,
                w.texture_size,
                w.size,
            )
            layouts[key] = {
                'text': w.text,
                'texture': list(w.texture_size),
                'size': list(w.size),
                'position': list(w.pos),
                'font_size': w.font_size,
            }
            self.click(w)
            yield from self.wait(
                lambda: (
                    self.active_debug is not None or self.active_selector is not None
                ),
                'Inventory button target missing:' + key,
            )
            yield from self.close_layers()
        audit = []
        for w in self.root.walk():
            if isinstance(w, Button) and w.parent is not None:
                w.texture_update()
                audit.append(
                    {
                        'text': w.text,
                        'texture': list(w.texture_size),
                        'size': list(w.size),
                        'overflow': w.texture_size[0] > w.width
                        or w.texture_size[1] > w.height,
                    }
                )
        (out / 'button_layout.json').write_text(
            json.dumps(
                {
                    'status': 'PASS',
                    'screen': [1080, 2210],
                    'density': Metrics.density,
                    'fontscale': Metrics.fontscale,
                    'take_buttons': layouts,
                    'core_button_audit': audit,
                    'scope': 'Isolated Windows simulation and real OS tap targets; not Samsung',
                },
                indent=2,
                ensure_ascii=False,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )


app = ButtonProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
