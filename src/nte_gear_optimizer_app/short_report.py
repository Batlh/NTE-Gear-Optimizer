"""Small default report, preserving every retained error and the last300events."""

from copy import deepcopy
import json
import math
import statistics

from .debug_journal import JSON_MARKER, PRIVACY_NOTICE
from .variant_summary import observation_enabled

GUIDE_FIELDS = {
    'StatID',
    'Unit',
    'TargetMinimum',
    'TargetMaximum',
    'BeforeAligned',
    'AfterAligned',
    'RawDelta',
    'Trend',
    'ReferenceUnavailableReason',
    'BeforeAttained',
    'AfterAttained',
    'StatusChange',
}


def brief_result(value):
    if not isinstance(value, dict):
        return value
    value = deepcopy(value)
    if isinstance(value.get('engine'), dict):
        engine = value['engine']
        if isinstance(engine.get('GuideReferenceBlock'), list):
            engine['GuideReferenceBlock'] = [
                {k: v for k, v in row.items() if k in GUIDE_FIELDS}
                for row in engine['GuideReferenceBlock']
            ]
    if 'guide' in value:
        raw = value.pop('guide')
        value['raw_guide_detail'] = (
            'Full provenance rows in the complete report; '
            + str(len(raw))
            + 'entries omitted here.'
        )
    return value


def brief_event(row):
    row = deepcopy(row)
    if 'frame_profile' in row:
        profile = row['frame_profile']
        row['frame_profile'] = {
            key: profile.get(key)
            for key in ['enabled', 'hook_status', 'frames_observed', 'raw_truncated']
        }
        row['frame_profile']['statistics'] = {
            key: {name: stats.get(name) for name in ['median', 'p95', 'max']}
            for key, stats in profile.get('statistics', {}).items()
            if stats is not None
            and key.endswith('_ms')
            and key not in ['elapsed_ms', 'interval_ms']
        }
        row['frame_profile']['inventory'] = {
            key: profile.get('inventory', {}).get(key)
            for key in ['widgets', 'canvas_instructions', 'page']
        }
    row.pop('utc', None)  # monotone ms + session + sequence remain on every row
    if 'result' in row:
        row['result'] = brief_result(row['result'])
    widget = row.get('widget')
    if isinstance(widget, dict):
        row['widget'] = {
            k: v
            for k, v in widget.items()
            if k not in ('depth', 'uid', 'in_white_subtree')
        }
    return row


def readable_event(row):
    fields = {
        k: row[k]
        for k in (
            'field',
            'raw',
            'normalized',
            'hint',
            'step',
            'selector',
            'new_id',
            'mode',
            'operation',
            'duration_ms',
            'kind',
            'accepted',
            'marked',
            'rejected',
            'skipped',
            'deferred',
            'cancelled',
            'classification',
            'distance_px',
            'max_distance_px',
            'touch_slop_px',
            'position',
        )
        if k in row
    }
    if isinstance(row.get('widget'), dict):
        w = row['widget']
        fields['target'] = w.get('field') or w.get('label') or w.get('class')
    if isinstance(row.get('result'), dict):
        fields['result'] = {
            k: row['result'].get('engine', {}).get(k)
            for k in ('Verdict', 'VerdictRatio', 'OutputStatus')
        }
    return (
        '#'
        + str(row.get('seq'))
        + ' +'
        + str(row.get('ms'))
        + 'ms '
        + str(row.get('event'))
        + ' '
        + json.dumps(fields, ensure_ascii=False, separators=(',', ':'))
    )


def draw_and_phase_summary(gestures):
    groups = {}
    spikes = []
    missing = 0
    for gesture in gestures:
        profile = gesture.get('frame_profile', {})
        variant = profile.get('render_variants') or {}
        mode = (
            variant.get('combination', 'UNKNOWN'),
            variant.get('result_cull_override'),
            observation_enabled(variant),
        )
        phases = gesture.get('motion_phases', {}).get('phases', {})
        # Device reports store the phase rows directly, not under phases.
        if not phases:
            phases = gesture.get('motion_phases', {})
        for phase in ('finger_down', 'inertia', 'last_200ms'):
            row = phases.get(phase, {})
            value = row.get('visible_motion_missed_slots_percent')
            key = (gesture.get('scroll', 'UNKNOWN'), *mode, phase)
            group = groups.setdefault(key, {'values': [], 'unverified': 0})
            if isinstance(value, (int, float)) and math.isfinite(value):
                group['values'].append(value)
            else:
                group['unverified'] += 1
        current = profile.get('draw_spikes')
        if current is None:
            # Backward-compatible extraction from old retained raw profiles.
            cols = profile.get('columns', [])
            current = [
                {
                    'view': gesture.get('scroll'),
                    'elapsed_from_touch_ms': values.get('elapsed_ms'),
                    'draw_dispatch_ms': values['draw_dispatch_ms'],
                    'observation': None,
                }
                for raw in profile.get('rows', [])
                if (values := dict(zip(cols, raw))).get('draw_dispatch_ms', 0) > 15
            ]
            missing += int(profile.get('raw_truncated', False))
        missing += max(0, profile.get('draw_spikes_total', len(current)) - len(current))
        spikes.extend(
            {**row, 'touch_id': gesture.get('touch_id'), 'event_ms': gesture.get('ms')}
            for row in current
        )
    rows = []
    for (view, combination, cull, observation, phase), group in sorted(
        groups.items(), key=lambda item: str(item[0])
    ):
        values = sorted(group['values'])
        rows.append(
            {
                'view': view,
                'combination': combination,
                'result_cull_override': cull,
                'draw_probe_enabled': observation,
                'phase': phase,
                'measured': len(values),
                'unverified': group['unverified'],
                'median_missed_percent': statistics.median(values) if values else None,
                'p90_missed_percent': values[math.ceil(0.9 * len(values)) - 1]
                if values
                else None,
            }
        )
    return {
        'phases': rows,
        'draw_spikes_over15ms': spikes[-256:],
        'omitted_spikes': max(0, len(spikes) - 256) + missing,
        'scope': 'Retained gestures only; physics-visible-motion cadence, not physical display timestamps. Null remains unverified. Texture GL-name changes do not prove GPU upload duration.',
    }


def render_short_report(payload):
    rows = payload['events']
    private_sessions = {
        row.get('session')
        for row in rows
        if row.get('event') == 'console_private_input'
    }
    rows = [
        (
            {
                k: v
                for k, v in row.items()
                if k
                in (
                    'event',
                    'session',
                    'seq',
                    'ms',
                    'monotonic_ns',
                    'action',
                    'method',
                    'stacktrace',
                )
            }
            | {'private_console_input': True}
        )
        if row.get('session') in private_sessions
        and row.get('private') is not False
        and row.get('event') in ('sdl_input_raw', 'android_input_connection')
        else row
        for row in rows
    ]
    errors = [
        row
        for row in rows
        if row.get('event') in ('exception', 'journal_storage_error')
        or row.get('stacktrace')
    ]
    value = {
        **payload,
        'report_mode': 'SHORT',
        'events': [brief_event(row) for row in rows[-300:]],
        'errors': errors,
        'retained_events_before_shortening': len(rows),
    }
    value['state'] = deepcopy(payload['state'])
    if 'result' in value['state']:
        value['state']['result'] = brief_result(value['state']['result'])
    scroll = value['state'].get('scroll_summary')
    if isinstance(scroll, dict) and isinstance(scroll.get('gestures'), list):
        scroll['phase_draw_summary'] = draw_and_phase_summary(scroll['gestures'])
        scroll['gestures'] = [brief_event(g) for g in scroll['gestures'][-10:]]
        scroll['detail_scope'] = (
            'Latest10gesture details; aggregate count/median from retained100.'
        )
    heading = [
        'NTE Gear Optimizer – Kurzbericht',
        PRIVACY_NOTICE,
        'Zeitangaben in Millisekunden. Vollständige Details bei Bedarf über „Vollständig“.',
        json.dumps(value['device'], ensure_ascii=False),
        'Langsamste 10 Vorgänge (>100 ms: LANGSAM):',
    ]
    heading.extend(
        ('LANGSAM | ' if row.get('over_100_ms') else '')
        + str(row['operation'])
        + ': '
        + str(row['duration_ms'])
        + ' ms'
        for row in value['performance_summary']['slowest_10']
    )
    heading += [
        'Karten-/Texturbeobachtung: '
        + (
            'AN'
            if observation_enabled(value['state'].get('render_variants') or {}) is True
            else 'AUS'
            if observation_enabled(value['state'].get('render_variants') or {}) is False
            else 'nicht erfasst'
        ),
        'Ergebniskarten vorwärmen (CPU-Wandzeit außerhalb von Gesten):',
        json.dumps(
            value['state'].get('result_texture_warmup', {}),
            ensure_ascii=False,
            separators=(',', ':'),
        ),
        'Phasen je Bereich (Median/p90) und Draw-Spitzen über 15 ms:',
        json.dumps(
            (scroll or {}).get('phase_draw_summary', {}),
            ensure_ascii=False,
            separators=(',', ':'),
        ),
        'Auswahlzeiten (Öffnen bis Zeilen bereit):',
        json.dumps(
            value.get('selector_summary', {}), ensure_ascii=False, separators=(',', ':')
        ),
        'Konsolenraster (Gesten, Ablehnungen und Zeiten):',
        json.dumps(
            value.get('console_summary', {}), ensure_ascii=False, separators=(',', ':')
        ),
        'Importe (Dauer, Mengen und Abbruch):',
        json.dumps(
            value.get('import_summary', {}), ensure_ascii=False, separators=(',', ':')
        ),
        'Scroll-Zusammenfassung:',
        json.dumps(
            value['state'].get('scroll_summary', {}),
            ensure_ascii=False,
            separators=(',', ':'),
        ),
        'Aktueller Zustand:',
        json.dumps(value['state'], ensure_ascii=False, separators=(',', ':')),
        'Alle Fehler aus dem erhaltenen Protokoll:',
    ]
    heading.extend(
        json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in errors
    )
    heading += ['Letzte 300 Ereignisse (oder weniger):']
    heading.extend(readable_event(row) for row in value['events'])
    return (
        '\n'.join(heading)
        + JSON_MARKER
        + json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        + '\n'
    )
