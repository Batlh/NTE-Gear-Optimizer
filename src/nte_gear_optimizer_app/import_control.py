"""Thread-safe progress and a single durable-import cancellation boundary."""

from collections import deque
from threading import Lock
from time import perf_counter


class ImportCancelled(Exception):
    pass


class ImportControl:
    def __init__(self):
        self.lock = Lock()
        self.cancelled = False
        self.committing = False
        self.current = 0
        self.total = 0
        self.stage = 'Lese Datei …'
        self.step = 1
        self.steps = 1
        self.history = deque(maxlen=256)
        self.record_validations = 0
        self.record_reuses = 0
        self.progress_percent = 0.0
        self.phase_current = 0
        self.phase_total = 0
        self.started = perf_counter()

    def cancel(self):
        with self.lock:
            if self.committing:
                return False
            self.cancelled = True
            return True

    def check(self):
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()

    def counted_record(self, *, reused=False):
        with self.lock:
            if reused:
                self.record_reuses += 1
            else:
                self.record_validations += 1

    def finish_unchanged(self):
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.step = self.steps
            self.stage = 'Unverändert'
            self.current = self.total
            self.progress_percent = 100.0
            self._observe()

    def phase(self, step, steps, stage):
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.step, self.steps, self.stage = step, steps, stage
            self.phase_current = self.phase_total = 0
            self._observe()

    def progress(self, current, total, stage=None):
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.phase_current, self.phase_total = current, total
            if total:
                percent = 100 * ((self.step - 1) + current / total) / self.steps
                self.progress_percent = max(self.progress_percent, min(100.0, percent))
            self.current = max(self.current, (self.step - 1) * total + current)
            self.total = max(self.total, self.steps * total, self.current)
            if stage is not None:
                self.stage = stage
            elif self.stage == 'Lese Datei …':
                self.stage = 'Prüfe'
            if current == 0 or current == total or current % 100 == 0:
                self._observe()

    def _observe(self):
        # Called under the existing lock, only at phase/coarse progress boundaries.
        self.history.append(
            dict(
                current=self.current,
                total=self.total,
                progress_percent=self.progress_percent,
                phase_current=self.phase_current,
                phase_total=self.phase_total,
                stage=self.stage,
                step=self.step,
                steps=self.steps,
                elapsed_ms=round((perf_counter() - self.started) * 1000, 3),
            )
        )

    def before_commit(self):
        # Called after validation/serialization, immediately before the atomic
        # pointer replacement. A successful cancel can never cross this gate.
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.committing = True
            self.stage = 'Speichere'
            self._observe()

    def snapshot(self):
        with self.lock:
            return dict(
                current=self.current,
                total=self.total,
                stage=self.stage,
                progress_percent=self.progress_percent,
                phase_current=self.phase_current,
                phase_total=self.phase_total,
                progress_history=list(self.history),
                record_validations=self.record_validations,
                record_reuses=self.record_reuses,
                step=self.step,
                steps=self.steps,
                cancelled=self.cancelled,
                committing=self.committing,
                duration_ms=(perf_counter() - self.started) * 1000,
            )


def summary_counts(rows):
    counts = dict(accepted=0, marked=0, rejected=0, skipped=0, deferred=0)
    names = {
        'übernommen': 'accepted',
        'markiert': 'marked',
        'abgewiesen': 'rejected',
        'übersprungen': 'skipped',
        'zurückgestellt': 'deferred',
    }
    for row in rows:
        counts[names[row['result']]] += 1
    return counts


def summary_text(counts):
    text = (
        f'{counts["accepted"]} übernommen / {counts["marked"]} markiert / '
        f'{counts["rejected"]} abgewiesen / {counts["skipped"]} übersprungen'
    )
    if counts['deferred']:
        text += f' / {counts["deferred"]} zurückgestellt'
    return text
