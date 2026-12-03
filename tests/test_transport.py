"""Transport behavior, independent of hosted providers and model content."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from threading import Event, Lock
import time

import httpx
import pytest

from config import ExtractionSettings, NEBIUS_API_PRICING
from pipeline.extraction import _request
from pipeline.transport import TransportPolicy, AttemptGate, AttemptCancelled, timeout_phase


class Clock:
    def __init__(self):
        self.now = 0.0
        self.waits = []
    def __call__(self):
        return self.now
    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


class Log:
    def __init__(self):
        self.events = []
    def emit(self, event, **details):
        self.events.append({"event": event, **details})


class Client:
    def __init__(self, *, failures=0):
        self.responses = self
        self.calls = []
        self.failures = failures
    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) <= self.failures:
            raise TimeoutError("PRIVATE PROVIDER CONTENT") from httpx.ReadTimeout("PRIVATE URL")
        return {"id": "controlled", "model": "deepseek-ai/DeepSeek-V4.1-Flash",
                "usage": {"input_tokens": 10, "output_tokens": 2}}


def test_phase_timeouts_and_versioned_roundtrip():
    policy = TransportPolicy()
    assert policy.timeout().as_dict() == {"connect": 120., "read": 240., "write": 120., "pool": 120.}
    assert TransportPolicy.from_dict(policy.to_dict()) == policy
    for key in ("version", "read_timeout_s"):
        bad = policy.to_dict()
        bad.pop(key)
        with pytest.raises(ValueError):
            TransportPolicy.from_dict(bad)
    with pytest.raises(ValueError):
        TransportPolicy.from_dict({**policy.to_dict(), "unknown": 1})


@pytest.mark.parametrize("bad", [0, -1, True, None, float("inf"), float("nan")])
def test_invalid_read_allowance_fails_before_network(bad):
    with pytest.raises(ValueError):
        TransportPolicy(read_timeout_s=bad).validate()


def test_spacing_uses_actual_starts_and_does_not_sum_with_backoff(tmp_path, monkeypatch):
    clock, log, client = Clock(), Log(), Client(failures=1)
    policy = TransportPolicy(min_start_interval_s=2)
    gate = AttemptGate(policy, sleep=clock.sleep, clock=clock)
    monkeypatch.setattr("pipeline.extraction.random.uniform", lambda a, b: 0)
    raw, attempts = _request(client, {"model": "test", "input": "fixed"}, tmp_path,
        ExtractionSettings(), log, "study_characteristics", clock.sleep, NEBIUS_API_PRICING,
        transport_policy=policy, attempt_gate=gate)
    assert clock.waits == [20.0]
    assert [a["attempt_started_offset_s"] for a in attempts] == [0.0, 20.0]
    assert attempts[0]["timeout_phase"] == "read"
    assert attempts[0]["estimated_cost_usd"] is None
    assert gate.metrics()["attempt_starts"] == 2
    assert gate.metrics()["peak_in_flight_attempts"] == 1
    assert all(c["timeout"].read == 240 for c in client.calls)
    assert "PRIVATE" not in json.dumps(log.events)
    assert raw["id"] == "controlled"


def test_gate_spaces_successive_starts_without_reserving_future_slots():
    clock = Clock()
    gate = AttemptGate(TransportPolicy(min_start_interval_s=2), clock=clock, sleep=clock.sleep)
    first = gate.begin()
    gate.end()
    second = gate.begin()
    gate.end()
    clock.now += 10
    third = gate.begin()
    gate.end()
    assert [x["attempt_started_offset_s"] for x in (first, second, third)] == [0, 2, 12]
    assert second["spacing_wait_s"] == 2
    assert third["spacing_wait_s"] == 0


def test_concurrent_actual_starts_are_spaced_and_inflight_is_bounded():
    gate = AttemptGate(TransportPolicy(min_start_interval_s=.01))
    starts, lock = [], Lock()
    def work(_):
        item = gate.begin()
        with lock:
            starts.append(item["attempt_started_offset_s"])
        time.sleep(.05)
        gate.end()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, range(8)))
    ordered = sorted(starts)
    assert all(b - a >= .0099 for a, b in zip(ordered, ordered[1:]))
    assert 2 <= gate.metrics()["peak_in_flight_attempts"] <= 4
    assert gate.metrics()["attempt_starts"] == 8


def test_stop_while_waiting_cancels_before_attempt():
    clock, stopped = Clock(), Event()
    def sleep(seconds):
        clock.sleep(seconds)
        stopped.set()
    gate = AttemptGate(TransportPolicy(min_start_interval_s=2), clock=clock, sleep=sleep, stopped=stopped)
    gate.begin()
    gate.end()
    with pytest.raises(AttemptCancelled):
        gate.begin()
    assert gate.metrics()["attempt_starts"] == 1


def test_legacy_scalar_timeout_and_request_body_unchanged(tmp_path):
    request = {"model": "test", "input": [{"role": "user", "content": "fixed"}]}
    old, new = Client(), Client()
    old_dir, new_dir = tmp_path/"old", tmp_path/"new"
    old_dir.mkdir(); new_dir.mkdir()
    _request(old, request, old_dir, ExtractionSettings(), Log(), "study", lambda _: None, NEBIUS_API_PRICING)
    policy = TransportPolicy()
    _request(new, request, new_dir, ExtractionSettings(), Log(), "study", lambda _: None, NEBIUS_API_PRICING,
             transport_policy=policy, attempt_gate=AttemptGate(policy))
    assert old.calls[0]["timeout"] == 120.0
    assert {k:v for k,v in new.calls[0].items() if k != "timeout"} == request
    assert {k:v for k,v in old.calls[0].items() if k != "timeout"} == request


def test_retries_still_capped_at_three_and_unknown_costs_preserved(tmp_path, monkeypatch):
    clock, policy, client = Clock(), TransportPolicy(), Client(failures=9)
    monkeypatch.setattr("pipeline.extraction.random.uniform", lambda a, b: 0)
    with pytest.raises(RuntimeError):
        _request(client, {"model": "test"}, tmp_path, ExtractionSettings(), Log(), "study", clock.sleep,
                 NEBIUS_API_PRICING, transport_policy=policy,
                 attempt_gate=AttemptGate(policy, clock=clock, sleep=clock.sleep))
    attempts = json.loads((tmp_path/"attempts.json").read_text())
    assert len(client.calls) == len(attempts) == 3
    assert clock.waits == [20, 40]
    assert not attempts[-1]["retry"]
    assert all(a["usage"] is None and a["estimated_cost_usd"] is None for a in attempts)


def test_timeout_phase_does_not_guess_from_error_messages():
    assert timeout_phase(RuntimeError("read timeout")) is None
    assert timeout_phase(httpx.PoolTimeout("private")) == "pool"


@pytest.mark.parametrize("name,phase", [("ReadTimeout", "read"), ("ConnectTimeout", "connect"),
                                      ("WriteTimeout", "write"), ("PoolTimeout", "pool")])
def test_openai_httpx2_timeout_cause_is_recognized(name, phase):
    httpx2 = pytest.importorskip("httpx2")
    from openai import APITimeoutError
    wrapped = APITimeoutError(request=httpx2.Request("POST", "https://example.invalid/responses"))
    wrapped.__cause__ = getattr(httpx2, name)("not persisted")
    assert timeout_phase(wrapped) == phase


def test_installed_sdk_enforces_phase_timeouts_without_implicit_retries():
    httpx2 = pytest.importorskip("httpx2")
    from openai import OpenAI, APITimeoutError
    captured = []
    def handle(request):
        captured.append(request.extensions["timeout"])
        raise httpx2.ReadTimeout("offline injected timeout", request=request)
    with OpenAI(api_key="offline-placeholder", base_url="https://example.invalid/v1", max_retries=0,
                http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(APITimeoutError) as caught:
            client.responses.create(model="offline", input="controlled", timeout=TransportPolicy().timeout())
    assert captured == [{"connect": 120., "read": 240., "write": 120., "pool": 120.}]
    assert timeout_phase(caught.value) == "read"


def test_delayed_intent_logging_cannot_defeat_actual_start_spacing(tmp_path):
    policy = TransportPolicy(min_start_interval_s=.05)
    gate, starts, lock, first_logging = AttemptGate(policy), [], Lock(), Event()
    class SlowLog(Log):
        def emit(self, event, **details):
            first_logging.set()
            time.sleep(.08)
            super().emit(event, **details)
    class TimedClient(Client):
        def create(self, **kwargs):
            with lock:
                starts.append(time.perf_counter())
            return super().create(**kwargs)
    def work(name, log):
        path = tmp_path/name
        path.mkdir()
        _request(TimedClient(), {"model": "test"}, path, ExtractionSettings(), log, name,
                 time.sleep, NEBIUS_API_PRICING, transport_policy=policy, attempt_gate=gate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(work, "slow", SlowLog())
        assert first_logging.wait(2)
        second = pool.submit(work, "fast", Log())
        first.result(); second.result()
    assert abs(starts[1] - starts[0]) >= .0499
