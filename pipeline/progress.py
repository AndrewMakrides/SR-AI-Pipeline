"""Readable live progress for a batch run, printed to the terminal as it happens.

``batch.jsonl`` stays the record of a run; these lines are only for watching it. The batch log
and each category's attempt log pass their events to ``note``; nothing is printed unless
``run_batch`` switches a printer on with ``reporting``. A printer error never reaches the run.
"""
from contextlib import contextmanager
import re
from threading import Lock
import time

CATEGORY_COUNT = 15
_sink = None


def note(event, details):
    """Hand one event to the active printer, if any; never raise."""
    sink = _sink
    if sink is None:
        return
    try:
        sink(event, details)
    except Exception:
        pass


@contextmanager
def reporting(printer):
    global _sink
    previous, _sink = _sink, printer
    try:
        yield printer
    finally:
        _sink = previous


def active():
    return _sink is not None


def short_name(paper):
    """``Eccles et al. - 2021 - …`` reads as ``Eccles 2021``; anything else is cut to 40 characters."""
    match = re.match(r"(.+?)(?: et al\.)? - (\d{4}) - ", paper or "")
    if match:
        return f"{match.group(1).split()[-1]} {match.group(2)}"
    paper = paper or "?"
    return paper if len(paper) <= 40 else paper[:39] + "…"


def _category(name):
    return (name or "?").replace("_", " ")


def _cause(details):
    if details.get("http_status"):
        return f"HTTP {details['http_status']}"
    if "timeout" in (details.get("error_type") or "").lower() or details.get("timeout_phase"):
        return "timeout"
    return "connection error"


def _money(value):
    return f"${value or 0:.2f}"


class BatchProgress:
    """Turns batch and category events into one readable line each."""

    def __init__(self, protocol, *, write=None, clock=time.monotonic):
        # Flush each line: when output goes to a file, buffering would hold progress back for minutes.
        write = write or (lambda line: print(line, flush=True))
        self.write, self.clock, self.lock = write, clock, Lock()
        self.sources = {job.get("paper"): [f["code"] for f in job.get("source_flags") or []]
                        for job in protocol.get("jobs", [])}
        self.total, self.index, self.done, self.failed, self.spent, self.elapsed = None, 0, 0, 0, 0.0, 0.0
        self.paper, self.costs = None, {}   # costs: each paper's record total so far, so a second pass adds only its own
        # A custom extraction route has no rates: its host's extraction and inclusion calls are unpriced, so a
        # bare "$0.00" would read as free. Its lines say the figure is the known (Jev) part only.
        self.unpriced_host = protocol.get("backup") == "custom"

    def _money(self, value):
        return _money(value) + (" known (host calls unpriced)" if self.unpriced_host else "")

    def _tag(self):
        paper = self.paper or {}
        if paper.get("pass", 1) > 1:
            return f"[pass {paper['pass']}]"
        return f"[{self.index}/{self.total}]" if self.total else f"[{self.index}]"

    def _summary(self):
        line = f"Batch: {self.done} done · {self.failed} failed · {self._money(self.spent)}"
        remaining = (self.total or 0) - self.done - self.failed
        if remaining > 0 and self.done:
            minutes = max(1, round(self.elapsed / self.done * remaining / 60))
            line += f" · about {minutes} min left"
        self.write(line)

    def __call__(self, event, details):
        with self.lock:
            handler = getattr(self, "_" + event, None)
            if handler is not None:
                handler(details)

    def _batch_started(self, d):
        self.total = d.get("scheduled")
        settings = " · ".join(str(v) for v in (d.get("model"), d.get("reasoning") and d["reasoning"] + " reasoning",
                                                d.get("workers") and f"{d['workers']} workers") if v)
        opening = f"Batch resumed: {self.total} new papers to run" if d.get("resume") else f"Batch started: {self.total} papers to run"
        self.write(opening + (" · " + settings if settings else ""))

    def _paper_started(self, d):
        number = d.get("pass") or 1
        if number == 1:
            self.index += 1
        categories = d.get("categories")
        self.paper = {"name": short_name(d.get("paper")), "paper": d.get("paper"), "pass": number,
                      "started": self.clock(), "finished": 0, "cost": 0.0,
                      "total": len(categories) if categories else CATEGORY_COUNT}
        count = len(categories or [])
        detail = "started" if number == 1 else f"second pass over {count} categor{'y' if count == 1 else 'ies'}"
        self.write(f"{self._tag()} {self.paper['name']} · {detail}")

    def _category_finished(self, d):
        paper = self.paper
        if paper is None:
            return
        paper["finished"] += 1
        paper["cost"] += d.get("known_cost_usd") or 0.0
        ok = d.get("status") in ("extracted", "partial", None)
        if ok and (paper["finished"] % 5 or paper["finished"] == paper["total"]):
            return   # Every fifth category, or any that failed; the paper's own line closes it.
        line = (f"{self._tag()} {paper['name']} · {paper['finished']}/{paper['total']} categories · "
                f"{self.clock() - paper['started']:.0f}s · {self._money(paper['cost'])} so far")
        if not ok:
            line += f" · {_category(d.get('category'))} {d['status']}"
        self.write(line)

    def _extraction_request_error(self, d):
        follow = f"retrying (attempt {(d.get('attempt') or 0) + 1})" if d.get("retry") else "no more retries"
        self.write(f"        {_category(d.get('category'))}: {_cause(d)}, {follow}")

    def _extraction_incomplete_retry(self, d):
        self.write(f"        {_category(d.get('category'))}: answer hit the output limit, retrying at low effort")

    def _paper_finished(self, d):
        name = (self.paper or {}).get("name") or short_name(d.get("paper"))
        flags = d.get("review_flags") or {}
        parts = [f"{self._tag()} {name} → {d.get('status')}", f"{d.get('elapsed_s') or 0:.0f}s",
                 self._money(d.get("known_cost_usd")), f"inclusion {d.get('inclusion') or 'pending'}",
                 f"{sum(flags.values())} review flags"]
        sources = self.sources.get(d.get("paper"))
        if sources:
            parts.append("source: " + ", ".join(sources))
        if d.get("unresolved_categories"):
            parts.append("unresolved: " + ", ".join(_category(c) for c in d["unresolved_categories"]))
        if d.get("unknown_charges_possible"):
            parts.append("possible unknown charge")
        self.write(" · ".join(parts))
        if (self.paper or {}).get("pass", 1) == 1:
            self.done += 1
        cost = d.get("known_cost_usd") or 0.0
        self.spent += cost - self.costs.get(d.get("paper"), 0.0)
        self.costs[d.get("paper")] = cost
        self.elapsed += d.get("elapsed_s") or (self.clock() - (self.paper or {}).get("started", self.clock()))
        self.paper = None
        self._summary()

    def _paper_recovered(self, d):
        """A paper finished by an earlier run: shown for context, not counted in this run's progress or spend."""
        self.costs[d.get("paper")] = d.get("known_cost_usd") or 0.0
        line = f"Recovered from the earlier run: {short_name(d.get('paper'))} → {d.get('status')} · {self._money(d.get('known_cost_usd'))}"
        if d.get("unresolved_categories"):
            line += " · unresolved: " + ", ".join(_category(c) for c in d["unresolved_categories"])
        self.write(line)

    def _paper_failed(self, d):
        name = (self.paper or {}).get("name") or short_name(d.get("paper"))
        self.write(f"{self._tag()} {name} ✗ failed while {d.get('stage') or 'running'} ({d.get('cause') or 'unknown cause'})")
        self.failed += 1
        self.paper = None
        self._summary()

    def _pass_skipped(self, d):
        self.write(f"[pass {d.get('pass')}] {short_name(d.get('paper'))} · skipped: {d.get('reason')}")

    def _batch_stopped(self, d):
        self.write(f"Batch stopped: {d.get('reason')}" + (f" (at {short_name(d['paper'])})" if d.get("paper") else ""))

    def _delivered(self, d):
        self.write(f"Delivered: {d.get('extracted', 0)} extracted, {d.get('partial', 0)} partial, {d.get('failed', 0)} failed · "
                   f"{self._money(d.get('known_cost_usd'))} · extracted_studies.xlsx")
