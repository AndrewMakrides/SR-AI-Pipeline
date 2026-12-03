"""Versioned client timeouts and a shared, run-local attempt start interval.

These settings never enter a model request body. Legacy callers continue using
their saved scalar timeout unless they explicitly supply this policy.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
from threading import Lock
import time

import httpx  # Imported here, not lazily: concurrent first imports inside worker threads raced (2026-11-02).

VERSION = "extraction-transport-v1"


@dataclass(frozen=True)
class TransportPolicy:
    read_timeout_s: float = 240.0
    connect_timeout_s: float = 120.0
    write_timeout_s: float = 120.0
    pool_timeout_s: float = 120.0
    min_start_interval_s: float = 0.0

    def validate(self):
        for name, value in asdict(self).items():
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0
                    or (name != "min_start_interval_s" and value == 0)):
                raise ValueError("Invalid transport policy: " + name)
        return self

    def to_dict(self):
        self.validate()
        return {"version": VERSION, **asdict(self)}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or value.get("version") != VERSION:
            raise ValueError("Unknown transport policy")
        expected = set(asdict(cls())) | {"version"}
        if set(value) != expected:
            raise ValueError("Incomplete or unknown transport policy fields")
        return cls(**{k: v for k, v in value.items() if k != "version"}).validate()

    def timeout(self):
        self.validate()
        return httpx.Timeout(connect=self.connect_timeout_s, read=self.read_timeout_s,
                             write=self.write_timeout_s, pool=self.pool_timeout_s)


class AttemptCancelled(RuntimeError):
    """A fatal stop occurred while an attempt was waiting to start."""


class AttemptGate:
    """Space actual starts, not queued jobs; do not hold a lock during a request."""
    def __init__(self, policy, *, sleep=time.sleep, clock=time.perf_counter, stopped=None):
        self.policy = policy.validate()
        self._sleep, self._clock, self._stopped = sleep, clock, stopped
        self._lock = Lock()
        self._origin = clock()
        self._next = self._origin
        self._active = self._peak = self._starts = 0
        self._total_wait = 0.0

    def begin(self):
        waiting_since = self._clock()
        while True:
            with self._lock:
                if self._stopped is not None and self._stopped.is_set():
                    raise AttemptCancelled("Run stopped before the next request")
                now = self._clock()
                delay = max(0.0, self._next - now)
                if delay <= 0:
                    self._next = now + self.policy.min_start_interval_s
                    self._active += 1
                    self._starts += 1
                    self._peak = max(self._peak, self._active)
                    waited = max(0.0, now - waiting_since)
                    self._total_wait += waited
                    return {"spacing_wait_s": waited,
                            "attempt_started_offset_s": now - self._origin,
                            "attempt_started_utc": datetime.now(timezone.utc).isoformat()}
            self._sleep(delay)

    def end(self):
        with self._lock:
            self._active -= 1

    def metrics(self):
        with self._lock:
            return {"attempt_starts": self._starts, "peak_in_flight_attempts": self._peak,
                    "summed_spacing_wait_s": self._total_wait,
                    "timing_note": "Spacing waits overlap across workers; their sum is not elapsed time."}


def timeout_phase(exc):
    """Record exception class/phase only, never provider exception text."""
    families = [httpx]
    try:
        # OpenAI 3.x uses httpx2 by default; older clients still use httpx.
        import httpx2
        families.append(httpx2)
    except ImportError:
        pass
    known = tuple((getattr(family, kind), phase) for family in families for kind, phase in (
        ("ConnectTimeout", "connect"), ("ReadTimeout", "read"),
        ("WriteTimeout", "write"), ("PoolTimeout", "pool")))
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        for kind, name in known:
            if isinstance(exc, kind):
                return name
        exc = exc.__cause__ or exc.__context__
    return None
