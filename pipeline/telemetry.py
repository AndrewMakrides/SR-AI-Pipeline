"""Console progress plus durable JSONL and SQLite runtime events."""
import json
import logging
from contextlib import contextmanager
from datetime import datetime, timezone


@contextmanager
def parsing_warnings():
    """Capture library warnings in the per-parse audit, retaining console logging."""
    messages = []

    class Collector(logging.Handler):
        def emit(self, record):
            if record.name.lower().startswith(("docling", "rapidocr")):
                messages.append(f"{record.name}: {record.getMessage()}")

    handler = Collector(level=logging.WARNING)
    # RapidOCR disables propagation; Docling uses the normal logger hierarchy.
    loggers = [logging.getLogger(), logging.getLogger("RapidOCR")]
    for logger in loggers:
        logger.addHandler(handler)
    try:
        yield messages
    finally:
        for logger in loggers:
            logger.removeHandler(handler)


class Telemetry:
    def __init__(self, output, storage, run_id):
        self.storage, self.run_id = storage, run_id
        self.path = output / "logs" / f"{run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, stage, **details):
        timestamp = datetime.now(timezone.utc).isoformat()
        row = {"run_id": self.run_id, "recorded_at": timestamp, "stage": stage, **details}
        with self.path.open("a") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.storage.event(self.run_id, timestamp, stage, details)
        print(f"[{stage}] {json.dumps(details, ensure_ascii=False)}", flush=True)
