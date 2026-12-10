"""Buffered CPU-side frame spans, not GPU timestamps or physical presentation."""

from collections import deque
from functools import wraps
import statistics, math, time
from .frame_attribution import Attribution, CATEGORIES
from .draw_probe import SCOPE as DRAW_SCOPE

CURRENT = None
PHASES = ('layout', 'canvas_build', 'keyboard_probe', 'viewport')


def summary(values):
    if not values:
        return None
    s = sorted(values)
    return {
        'n': len(s),
        'median': round(statistics.median(s), 4),
        'p95': round(s[math.ceil(0.95 * len(s)) - 1], 4),
        'max': round(s[-1], 4),
        'sum': round(sum(s), 4),
    }


def phase(name):
    def decorate(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            p = CURRENT
            if p is None or not p.recording():
                return fn(*args, **kwargs)
            t = p.clock()
            try:
                return fn(*args, **kwargs)
            finally:
                p.add(name, (p.clock() - t) * 1000)
                p.attribution.span(name, t, p.clock())

        return call

    return decorate


def install_layout_hook():
    from kivy.uix.boxlayout import BoxLayout

    if not getattr(BoxLayout.do_layout, '_nte_profiled', False):
        wrapped = phase('layout')(BoxLayout.do_layout)
        wrapped._nte_profiled = True
        BoxLayout.do_layout = wrapped


def inventory(root):
    widgets = list(root.walk())
    seen = set()
    types = {}

    def visit(node):
        if id(node) in seen:
            return
        seen.add(id(node))
        name = type(node).__name__
        types[name] = types.get(name, 0) + 1
        for child in getattr(node, 'children', []):
            visit(child)

    visit(root.canvas)
    return {
        'widgets': len(widgets),
        'widget_types': {
            n: sum(type(w).__name__ == n for w in widgets)
            for n in sorted({type(w).__name__ for w in widgets})
        },
        'canvas_instructions': len(seen),
        'instruction_types': types,
        'scope': 'Current attached root only, sampled outside gestures; cached pages not attached are excluded.',
    }


class FrameProfiler:
    columns = [
        'elapsed_ms',
        'interval_ms',
        'layout_ms',
        'canvas_build_ms',
        'keyboard_probe_ms',
        'viewport_ms',
        'draw_dispatch_ms',
        'flip_call_wall_ms',
        'layout_calls',
        'canvas_build_calls',
        'gpu_finish_wall_ms',
    ]

    def __init__(self, window, active, clock=time.perf_counter):
        global CURRENT
        CURRENT = self
        self.window, self.active, self.clock = window, active, clock
        self.enabled = True
        self.attribution = Attribution(self.recording, clock)
        self.attribution_rows = deque(maxlen=1200)
        self.page_entry = None
        self.page_epoch = 0
        self.page_entered_at = self.clock()
        self.entry_gestures = 0
        self.gesture_entry = None
        self.draw_observations = deque(maxlen=1200)
        self.draw_spikes = deque(maxlen=64)
        self.draw_spike_total = 0
        self.draw_observation = None
        self.draw_observer_active = False
        self.pages_seen = set()
        self.first_view = None
        self.runtime_hooks = None
        self.gc_policy = None
        self.rows = deque(maxlen=1200)
        self.total = 0
        self.pending = {}
        self.started = clock()
        self.last = None
        self.draw_start = None
        self.draw_ms = 0
        self.cached_inventory = {}
        self.next_root = None
        self.hook_status = 'NOT_INSTALLED'
        self.variants = None
        self.flips_total = 0
        self.gesture_count = 0
        self.gesture_mark = None
        self.gesture_head = []
        self.gesture_context = {}
        self.first_gesture_start = None
        self.recent_gesture_starts = deque(maxlen=8)
        self.gpu_rows = deque(maxlen=1200)
        self.gpu_current = None
        self.draw_end = None
        if window is not None:
            window.bind(on_draw=self.before_draw, on_flip=self.before_flip)
            self.original_flip = window.flip
            try:
                window.flip = self.flip
                self.hook_status = 'ACTUAL_WINDOW_FLIP_CALL'
            except AttributeError, TypeError:
                self.hook_status = 'UNVERIFIED_FLIP_NOT_WRITABLE'

    def recording(self):
        return self.enabled and self.active()

    def add(self, name, ms):
        old = self.pending.get(name, (0, 0))
        self.pending[name] = (old[0] + ms, old[1] + 1)

    def enter_page(self, label):
        if label != self.page_entry:
            self.page_entry = label
            self.page_epoch += 1
            self.page_entered_at = self.clock()
            self.entry_gestures = 0

    def begin(self):
        self.attribution.clear_rollup()
        self.attribution.reset()
        self.attribution_rows.clear()
        self.view_label = None
        self.gesture_entry = None
        self.first_view = None
        self.rows.clear()
        self.draw_observations.clear()
        self.draw_spikes.clear()
        self.draw_spike_total = 0
        self.draw_observation = None
        self.gpu_rows.clear()
        self.pending.clear()
        self.total = 0
        self.started = self.clock()
        self.last = None
        self.draw_start = None

    def gesture_started(self):
        self.gesture_mark = self.clock()
        self.gesture_count += 1
        self.gesture_head = []
        if self.variants is not None:
            self.variants.begin_gesture()
            snapshot = getattr(self.variants, 'start_snapshot', None)
            self.gesture_context = (
                snapshot()
                if callable(snapshot)
                else {'status': 'UNVERIFIED_START_CONTEXT'}
            )
        else:
            self.gesture_context = {}
        if self.gc_policy is not None:
            self.gc_policy.begin()

    def note_view(self, label):
        if self.view_label is None:
            self.view_label = label
            if label == self.page_entry:
                self.entry_gestures += 1
                self.gesture_entry = {
                    'elapsed_since_entry_ms': round(
                        (self.clock() - self.page_entered_at) * 1000, 4
                    ),
                    'page': label,
                    'epoch': self.page_epoch,
                    'gesture_since_entry': self.entry_gestures,
                    'first_after_entry': self.entry_gestures == 1,
                }
            self.first_view = label not in self.pages_seen

    def queue_inventory(self, root, page=None):
        self.next_root = root
        self.next_page = page

    def idle_inventory(self):
        if (
            self.next_root is not None
            and not self.active()
            and (self.gc_policy is None or not self.gc_policy.busy())
        ):
            self.cached_inventory = inventory(self.next_root)
            self.cached_inventory['page'] = self.next_page
            if self.variants is not None:
                self.variants.prepare_draw_probe()
            self.next_root = None

    def before_draw(self, *args):
        self.draw_start = self.clock() if self.recording() else None
        self.draw_end = None
        self.draw_observation = None
        self.draw_observer_active = bool(
            self.variants is not None
            and getattr(self.variants, 'draw_probe_enabled', False)
            and getattr(self.variants, 'draw_probe', None) is not None
        )
        if self.draw_start is not None and self.draw_observer_active:
            # Observation before the measured draw, no GL side effects.
            observer_start = self.clock()
            self.variants.draw_before()
            self.draw_start = self.clock()
            self.attribution.span('measurement', observer_start, self.draw_start)

    def before_flip(self, *args):
        if self.draw_start is not None:
            self.draw_end = self.clock()
            self.draw_ms = (self.draw_end - self.draw_start) * 1000
            if self.variants is not None and self.draw_observer_active:
                self.draw_observation = self.variants.draw_after()
                self.attribution.span('measurement', self.draw_end, self.clock())
        if self.hook_status != 'ACTUAL_WINDOW_FLIP_CALL' and self.recording():
            self.record(None)

    def flip(self, *args, **kwargs):
        self.flips_total += 1
        if not self.recording():
            return self.original_flip(*args, **kwargs)
        self.gpu_current = None
        if self.variants is not None:
            span = self.variants.gpu_sync()
            if span is not None:
                start, end = span
                self.gpu_current = (end - start) * 1000
                self.gpu_rows.append(self.gpu_current)
                self.attribution.span('gpu_sync', start, end)
        t = self.clock()
        try:
            return self.original_flip(*args, **kwargs)
        finally:
            self.record((self.clock() - t) * 1000)

    def record(self, flip_ms):
        now = self.clock()
        observer_started = now

        def get(n):
            return self.pending.get(n, (0, 0))

        row = [
            1000 * (now - self.started),
            1000 * (now - self.last) if self.last is not None else None,
            *(get(n)[0] for n in PHASES),
            self.draw_ms,
            flip_ms,
            get('layout')[1],
            get('canvas_build')[1],
            self.gpu_current,
        ]
        lower = self.last if self.last is not None else self.started
        if self.draw_start is not None:
            draw_end = (
                self.draw_end
                if self.draw_end is not None
                else now - ((flip_ms or 0) + (self.gpu_current or 0)) / 1000
            )
            self.attribution.span('draw', self.draw_start, draw_end)
        if flip_ms is not None:
            self.attribution.span('flip', now - flip_ms / 1000, now)
        attribution_row = self.attribution.frame(lower, now)
        attribution_row['interval_available'] = self.last is not None
        self.attribution_rows.append(attribution_row)
        self.rows.append([round(v, 4) if isinstance(v, float) else v for v in row])
        observation = {
            'frame': self.total + 1,
            'elapsed_from_touch_ms': round(row[0], 4),
            'elapsed_from_slop_ms': round((now - self.gesture_mark) * 1000, 4)
            if self.gesture_mark is not None
            else None,
            'view': self.view_label,
            'entry': self.gesture_entry,
            'draw_dispatch_ms': round(self.draw_ms, 4),
            'result_cull_override': getattr(
                self.variants, 'result_cull_override', None
            ),
            'observation': self.draw_observation,
        }
        if self.draw_observation is not None:
            self.draw_observations.append(observation)
        if self.draw_ms > 15:
            self.draw_spike_total += 1
            self.draw_spikes.append(observation)
        self.total += 1
        self.last = now
        self.pending.clear()
        self.draw_start = None
        self.draw_ms = 0
        if self.gesture_mark is not None and len(self.gesture_head) < 10:
            elapsed = (now - self.gesture_mark) * 1000
            previous = (
                self.gesture_head[-1]['elapsed_from_slop_ms']
                if self.gesture_head
                else 0
            )
            self.gesture_head.append(
                {
                    'frame': len(self.gesture_head) + 1,
                    'elapsed_from_slop_ms': elapsed,
                    'interval_from_slop_or_previous_ms': elapsed - previous,
                    'draw_dispatch_ms': row[6],
                    'flip_call_wall_ms': flip_ms,
                }
            )
        self.attribution.span('measurement', observer_started, self.clock())

    def finish(self):
        try:
            return self._finish()
        finally:
            if self.variants is not None:
                self.variants.end_gesture()

    def start_profile_snapshot(self):
        return {
            'first': self.first_gesture_start,
            'recent': list(self.recent_gesture_starts),
            'scope': 'First10 actual Window flips after slop crossing; bounded first-ever plus8recent gestures, independent of raw-tail eviction. Not physical presentation timestamps.',
        }

    def _finish(self):
        head = None
        if self.gesture_mark is not None:
            head = {
                'gesture': self.gesture_count,
                'view': self.view_label,
                'first_on_view': self.first_view,
                'context': self.gesture_context,
                'frames': list(self.gesture_head),
            }
            if self.gesture_head:
                if self.first_gesture_start is None:
                    self.first_gesture_start = head
                self.recent_gesture_starts.append(head)
            self.gesture_mark = None
            self.gesture_head = []
        if self.gc_policy is not None:
            self.gc_policy.end()
        rows = list(self.rows)
        attribution_frames = list(self.attribution_rows)
        valid = [f for f in attribution_frames if f['interval_available']]
        attribution_summary = {
            'complete_intervals': len(valid),
            'unassigned_ms': summary([f['unassigned_ms'] for f in valid]),
            'exclusive_total_ms': {
                name: sum(f['exclusive_ms'][i] for f in valid)
                for i, name in enumerate(CATEGORIES)
            },
            'gc_events': sum(len(f['gc_events']) for f in attribution_frames),
            'gc_counts_by_generation': [
                sum(f['gc_counts'][g] for f in attribution_frames) for g in range(3)
            ],
            'input_calls': sum(f['input_calls'] for f in attribution_frames),
            'clock_calls': sum(f['clock_calls'] for f in attribution_frames),
            'texture_changes': sum(f['texture_changes'] for f in attribution_frames),
            'overflow': sum(f['overflow'] for f in attribution_frames),
            'scope': 'Same retained frame window as raw rows; truncation is explicit. Summary survives removal of raw frames from older gestures.',
        }
        result = {
            'enabled': self.enabled,
            'page_entry': self.gesture_entry,
            'draw_spikes': list(self.draw_spikes),
            'draw_spikes_total': self.draw_spike_total,
            'draw_spikes_truncated': self.draw_spike_total > len(self.draw_spikes),
            'draw_observations': list(self.draw_observations),
            'draw_observation_scope': DRAW_SCOPE
            if self.draw_observer_active
            else 'OFF_NO_CARD_OR_TEXTURE_OBSERVATION',
            'draw_observation_active': self.draw_observer_active,
            'draw_card_catalog': [meta for _, meta in self.variants.draw_probe.cards]
            if getattr(self.variants, 'draw_probe', None) is not None
            else [],
            'gesture_start_first10': head,
            'hook_status': self.hook_status,
            'frames_observed': self.total,
            'rows_retained': len(rows),
            'raw_truncated': self.total > len(rows),
            'columns': self.columns,
            'statistics': {
                name: summary([r[i] for r in rows if r[i] is not None])
                for i, name in enumerate(self.columns)
            },
            'inventory': self.cached_inventory
            if self.next_root is None
            else {
                'status': 'UNVERIFIED_PENDING_IDLE_SAMPLE',
                'requested_view': self.next_page,
                'scope': 'Do not attribute the previous root inventory to a newly opened modal.',
            },
            'gc_policy': self.gc_policy.snapshot()
            if self.gc_policy is not None
            else None,
            'attribution': {
                'schema': 2,
                'categories': CATEGORIES,
                'callback_names': self.attribution.names[:],
                'clock_idle_hook': self.runtime_hooks is not None
                and self.runtime_hooks.original_idle is not None,
                'input_poll_hook': self.runtime_hooks is not None
                and self.runtime_hooks.original_poll is not None,
                'frames': attribution_frames,
                'summary': attribution_summary,
                'first_scroll_on_view': self.first_view,
                'view_label': getattr(self, 'view_label', None),
                'runtime_hooks': self.runtime_hooks.status
                if self.runtime_hooks
                else 'NOT_INSTALLED',
                'texture_scope': 'CoreLabel.refresh new texture identities only; not all GPU allocations/image uploads. First-scroll flag refers to current page, not physical visibility.',
                'accounting': 'Exclusive interval union with priority; unassigned includes scheduler/idle/driver gaps and observer overhead. Clock totals are inclusive; do not add them again. Overflow makes attribution incomplete.',
            },
            'rows': rows,
            'render_variants': self.variants.gesture_snapshot()
            if self.variants is not None
            else None,
            'gpu_finish': {
                'statistics_ms': summary(self.gpu_rows),
                'samples': len(self.gpu_rows),
                'over_100_ms': sum(value > 100 for value in self.gpu_rows),
                'scope': 'glFinish CPU wall wait before actual native flip; perturbs timing; not pure GPU execution time.',
            },
            'scope': 'Buffered CPU wall spans; BoxLayout calls; draw dispatch includes canvas submission; flip includes driver/OS wait, not GPU execution timing. Inclusive/nested spans must not be summed as exclusive costs.',
        }
        if rows and getattr(self, 'view_label', None) is not None:
            self.pages_seen.add(self.view_label)
        self.rows.clear()
        self.gpu_rows.clear()
        self.attribution_rows.clear()
        self.pending.clear()
        self.total = 0
        self.last = None
        return result

    def stop(self):
        global CURRENT
        if self.variants is not None:
            self.variants.end_gesture()
        if self.gc_policy is not None:
            self.gc_policy.stop()
        if self.runtime_hooks is not None:
            self.runtime_hooks.stop()
        if self.window is not None:
            self.window.unbind(on_draw=self.before_draw, on_flip=self.before_flip)
            if self.hook_status == 'ACTUAL_WINDOW_FLIP_CALL':
                self.window.flip = self.original_flip
        if CURRENT is self:
            CURRENT = None
