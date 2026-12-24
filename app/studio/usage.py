"""One generation, one stage log. Never collect prompts, credentials or provider bodies."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

_active = ContextVar("studio_run", default=None)


class Run:
    def __init__(self, cfg, progress):
        self.started = monotonic()
        self.progress = progress
        self.stage = "Генерация"
        self.calls = []
        self.review = {}
        self.draft = None
        self.warnings = []
        self.config = {k: cfg[k] for k in ("topic", "level", "provider", "model", "effort")}

    def advance(self, stage):
        self.stage = stage
        if self.progress:
            self.progress(stage)

    def summary(self, status, error=""):
        measured = [c for c in self.calls if c.get("input") is not None and c.get("output") is not None]
        totals = dict(calls=len(self.calls), measured=len(measured),
                      input=sum(c["input"] for c in measured), output=sum(c["output"] for c in measured))
        totals["tokens"] = totals["input"] + totals["output"] if len(measured) == len(self.calls) else None
        return dict(**self.config, status=status, seconds=round(monotonic()-self.started, 2),
                    calls=self.calls, totals=totals, stage=self.stage, warnings=self.warnings, error=error)

    @contextmanager
    def track(self):
        token = _active.set(self)
        try:
            yield
        finally:
            _active.reset(token)


@contextmanager
def invocation(provider, model, kind="text"):
    """A provider can omit usage or time out. Missing counts are never treated as measured zeros."""
    run = _active.get()
    row = dict(provider=provider, model=model, kind=kind, input=None, output=None)
    if run:
        row["stage"] = run.stage
        run.calls.append(row)
    start = monotonic()
    try:
        yield row
    except Exception:
        row["failed"] = True
        raise
    finally:
        row["seconds"] = round(monotonic()-start, 2)


def counts(row, data):
    if not isinstance(data, dict):
        return
    for target, names in (("input", ("prompt_eval_count", "prompt_tokens", "input_tokens")),
                          ("output", ("eval_count", "completion_tokens", "output_tokens"))):
        for key in names:
            value = data.get(key)
            if type(value) is int and value >= 0:
                row[target] = value
                break
