from nte_gear_optimizer_app.guide_layout import (
    guide_columns,
    safe_stat_label,
    minimum_word_width,
)


def model():
    return {
        'columns': [{'label': 'Day Off'}, {'label': 'The Rain That Shook the World'}],
        'rows': [
            {'label': 'Chaos-Schaden', 'cells': [{'value': '10 %'}, {'value': '10 %'}]},
            {'label': 'Zyklusstärke', 'cells': [{'value': '250'}, {'value': '50'}]},
        ],
    }


def test_two_profiles_fit_on_required_widths_by_measurement():
    for scale in [1, 1.1, 1.15]:

        def measure(text):
            return len(text) * 7 * scale

        stacked, widths = guide_columns(model(), 379, measure)
        assert not stacked
        assert sum(widths) + 16 <= 379.000001
        assert widths[0] >= minimum_word_width('Zyklusstärke', measure)


def test_small_width_stacks_and_hyphen_only_break():
    def measure(text):
        return len(text) * 10

    assert guide_columns(model(), 180, measure)[0]
    assert safe_stat_label('Chaos-Schaden', 90, measure) == 'Chaos-\nSchaden'
    assert safe_stat_label('Zyklusstärke', 90, measure) == 'Zyklusstärke'
    assert minimum_word_width('10\u00a0%', measure) == 40
