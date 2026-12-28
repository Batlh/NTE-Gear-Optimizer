"""Pure font-metric geometry, without starting Kivy or any local UI."""

from nte_gear_optimizer_app.inventory_row_geometry import row_height, wrapped_lines


def test_unknown_multiline_and_large_font_do_not_fit_fixed_88_row():
    text = '⚠ Form ergänzen · unbekannt\n+unbekannt\nANG unbekannt / LP unbekannt\nStück 0000...000000'
    height = row_height([(text, 'id')], 267, lambda t: len(t) * 11, 23, 88, 16)
    assert height >= 6 * 23 + 16


def test_long_word_counts_glyph_edges_not_total_width_division():
    assert wrapped_lines('WWW', 30, lambda t: len(t) * 20) == 3


def test_wide_rows_keep_normal_minimum_and_explicit_empty_lines():
    assert row_height([('Ark\nStück', 'id')], 800, len, 16, 88, 16) == 88
    assert wrapped_lines('a\n\nb', 100, len) == 3


def test_measurement_cache_is_shared_across_2000_rows():
    calls = []

    def measure(text):
        calls.append(text)
        return len(text) * 8

    row_height(
        [('Modul\nANG 84 / LP 1120', str(i)) for i in range(2000)],
        260,
        measure,
        20,
        88,
        16,
    )
    assert len(calls) < 15
