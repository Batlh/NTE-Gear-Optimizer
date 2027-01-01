"""Same-byte hosted check of actual font scaling in the source picture driver."""

from pathlib import Path
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT = map(lambda s: Path(s).resolve(), sys.argv[1:3])
FONT = sys.argv[3]
os.chdir(ROOT)
# The source driver must set its requested value itself, before Kivy imports.
os.environ.pop('KIVY_METRICS_FONTSCALE', None)
os.environ['KIVY_METRICS_DENSITY'] = '1'
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
source = ROOT / 'ci/phase2d5d/console_images_windows.py'
sys.argv = [str(source), '411x860', FONT]
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace('build/d5d_console_images', (OUT / 'helpers').as_posix())
ns = {'__file__': str(source), '__name__': '_e05_original_image_driver'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Probe']
from kivy.metrics import Metrics
from kivy.core.text import Label as CoreLabel


def expected_texture_height(label, font_size):
    text = CoreLabel(
        text=label.text,
        font_name=label.font_name,
        font_size=font_size,
        bold=label.bold,
        italic=label.italic,
        text_size=label.text_size,
        halign=label.halign,
        valign=label.valign,
        line_height=label.line_height,
    )
    text.refresh()
    return text.texture.size[1]


class Probe(Base):
    def capture_view(self, out, name):
        super().capture_view(out, name)
        con = self.inventory_menu.console
        cards = []
        for identifier, _, widget in con.selector.rendered_rows():
            cards.append(
                {
                    'id': identifier,
                    'title_font_size': widget.parts['title'].font_size,
                    'title_texture': list(widget.parts['title'].texture_size),
                    'expected_title_texture_height': expected_texture_height(
                        widget.parts['title'], 16 * float(FONT) * Metrics.density
                    ),
                    'main_font_size': widget.parts['main'].font_size,
                    'main_texture': list(widget.parts['main'].texture_size),
                    'expected_main_texture_height': expected_texture_height(
                        widget.parts['main'], 15 * float(FONT) * Metrics.density
                    ),
                }
            )
        image = out / ('modal_' + name + '.png')
        self.font_measurement = {
            'requested': float(FONT),
            'readback': Metrics.fontscale,
            'footer_text': con.footer.text,
            'footer_font_size': con.footer.font_size,
            'footer_height': con.footer.height,
            'footer_texture': list(con.footer.texture_size),
            'expected_footer_texture_height': expected_texture_height(
                con.footer, 13 * float(FONT) * Metrics.density
            ),
            'density': Metrics.density,
            'cards': cards,
            'image': str(image),
            'image_sha256': hashlib.sha256(image.read_bytes()).hexdigest().upper(),
        }


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
proof = app.font_measurement
proof['test_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest().upper()
proof['source'] = str(ROOT)
errors = []
if abs(proof['readback'] - float(FONT)) > 1e-6:
    errors.append('actual_font_scale_not_requested')
expected = 13 * float(FONT) * Metrics.density
if abs(proof['footer_font_size'] - expected) > 0.01:
    errors.append('footer_font_size_not_requested')
if any(
    abs(c['title_font_size'] - 16 * float(FONT) * Metrics.density) > 0.01
    or abs(c['main_font_size'] - 15 * float(FONT) * Metrics.density) > 0.01
    for c in proof['cards']
):
    errors.append('card_font_size_not_requested')
if proof['footer_texture'][1] != proof['expected_footer_texture_height']:
    errors.append('footer_texture_height_not_requested')
if any(
    c['title_texture'][1] != c['expected_title_texture_height']
    or c['main_texture'][1] != c['expected_main_texture_height']
    for c in proof['cards']
):
    errors.append('card_texture_height_not_requested')
if proof['footer_texture'][1] > proof['footer_height']:
    errors.append('footer_clipped')
proof.update(errors=errors, status='FAIL' if errors else 'PASS')
OUT.mkdir(parents=True, exist_ok=True)
(OUT / 'FONT_RESULT.json').write_text(
    json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n'
)
print(proof['source'], FONT, proof['readback'], proof['status'])
sys.exit(bool(errors))
