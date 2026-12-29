"""Hosted Windows only: real card child containment, not empty parent texture."""

from pathlib import Path
import os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
r = Path.cwd()
sys.path.insert(0, str(r / 'tools'))
sys.path.insert(0, str(r))
if len(sys.argv) == 1:
    import subprocess

    for size, font in [('411x860', '1'), ('320x640', '1.3')]:
        subprocess.run([sys.executable, __file__, size, font], check=True, timeout=420)
    raise SystemExit(0)
source = r / 'ci/phase2d4/current_windows.py'
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace("'build/d4_current_windows'", "'build/d5_cards_windows'")
namespace = {'__name__': '_d5_cards_probe', '__file__': str(source)}
exec(compile(raw, str(source), 'exec'), namespace)
Base = namespace['Probe']
out = namespace['out']


class Probe(Base):
    def scenarios(self):
        self.evidence = []
        yield from self.inventory_gallery()

    def inventory_gallery(self):
        for delay in super().inventory_gallery():
            yield delay
            if not self.active_selector:
                continue
            for _, _, row in self.selector_rows:
                if not hasattr(row, 'parts'):
                    continue
                for name, label in row.parts.items():
                    if not label.text:
                        continue
                    assert round(label.x) >= round(row.x), ('CARD_LEFT', name)
                    assert round(label.right) <= round(row.right), ('CARD_RIGHT', name)
                    assert round(label.y) >= round(row.y), (
                        'CARD_BOTTOM',
                        name,
                        label.y,
                        row.y,
                    )
                    assert round(label.top) <= round(row.top), ('CARD_TOP', name)
                    assert round(label.texture_size[0]) <= round(label.width), (
                        'CARD_TEXT_WIDTH',
                        name,
                    )
                    assert round(label.texture_size[1]) <= round(label.height), (
                        'CARD_TEXT_HEIGHT',
                        name,
                    )
                self.evidence.append(
                    {
                        'case': 'CARD_CHILD_CONTAINMENT',
                        'status': 'PASS',
                        'parts': len(row.parts),
                        'row_height': row.height,
                    }
                )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
