"""User-facing words only; raw result codes and diagnostics remain unchanged."""

import re


def outcome_label(value):
    return {
        'ACCEPTED': 'übernommen',
        'COPIED': 'als Kopie übernommen',
        'SKIPPED': 'übersprungen',
        'REJECTED': 'abgewiesen',
        'DEFERRED': 'zurückgestellt',
        'UNKNOWN': 'unbekannt',
    }.get(value, value)


def human_message(value):
    text = str(value) if value is not None else ''
    if '\n' in text:
        text = next(
            (line for line in reversed(text.splitlines()) if line.strip()),
            'Der Vorgang konnte nicht abgeschlossen werden.',
        )
    if 'INV-R07' in text or any(
        term in text.casefold()
        for term in (
            'unknown id',
            'unbekannte id',
            'unknown character',
            'unknown ark',
            'unbekannte kennung',
        )
    ):
        return 'In dieser App-Version unbekannt. Bitte App aktualisieren.'
    text = re.sub(r'^(?:[A-Za-z_.]*Error:\s*)+', '', text)
    text = re.sub(r'^(?:Error:\s*|INV-[A-Z][0-9]+:\s*)+', '', text)
    if text.startswith(('Invalid ', 'Missing ', 'Unknown ', 'Unsupported ')):
        return 'Die Angaben passen nicht zum erwarteten Aufbau. Bitte die Datei prüfen.'
    text = text.replace('ERR_LAYOUT_BLOCKED_CELL', 'Feld gesperrt')
    text = re.sub(r'ERR_[A-Z0-9_]+', 'Platzierungsangaben prüfen', text)
    text = re.sub(
        r'\$\.substats\[(\d+)\]', lambda m: 'Nebenwert ' + m.group(1) + ' ·', text
    )
    text = re.sub(r'\$\.main_stats\.[A-Z_]+', 'Hauptwert ·', text)
    text = text.replace('$.main_stat', 'Hauptwert ·').replace(
        '$.secondary_stat', 'Zusatzwert ·'
    )
    text = text.replace(
        'nicht in diesen Vergleich übernehmbar', 'für diesen Vergleich nicht nötig'
    )
    text = re.sub(r'\$\.[A-Za-z0-9_.\[\]]+', 'betroffenes Feld', text)
    if 'STAT_' in text:
        from .inventory_fields import display_choice

        text = re.sub(
            r'STAT_[A-Z0-9_]+',
            lambda m: (
                lambda label: 'unbekannter Wert' if label.startswith('STAT_') else label
            )(display_choice('stat_id', m.group(), {})),
            text,
        )
    text = re.sub(
        r'substats(?:\[(\d+)\]|\.(\d+))(?:\.[a-z_]+)*',
        lambda m: 'Nebenwert ' + str(int(m.group(1) or m.group(2)) + 1),
        text,
    )
    for raw, label in [
        ('main_stats', 'Hauptwerte'),
        ('main_stat', 'Hauptwert'),
        ('secondary_stat', 'Zusatzwert'),
        ('source_refs', 'Herkunft'),
        ('Paket-', ''),
    ]:
        text = text.replace(raw, label)
    return text


def displayed_rows(rows):
    return [
        {
            **row,
            'display_result': outcome_label(row['result']),
            'display_reason': human_message(row.get('reason', '')),
        }
        for row in rows
    ]
