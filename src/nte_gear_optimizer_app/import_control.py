"""Thread-safe progress and a single durable-import cancellation boundary."""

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
        self.stage = 'Prüfe'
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

    def progress(self, current, total, stage='Prüfe'):
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.current, self.total, self.stage = current, total, stage

    def before_commit(self):
        # Called after validation/serialization, immediately before the atomic
        # pointer replacement. A successful cancel can never cross this gate.
        with self.lock:
            if self.cancelled:
                raise ImportCancelled()
            self.committing = True
            self.stage = 'Speichere'

    def snapshot(self):
        with self.lock:
            return dict(
                current=self.current,
                total=self.total,
                stage=self.stage,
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
