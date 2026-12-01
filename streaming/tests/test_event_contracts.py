"""The event generator must produce events that match contracts/events/*.schema.json."""
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("BASKETS_FILE", str(ROOT / "data/sample/baskets.jsonl"))
os.environ.setdefault("STOCK_FILE", str(ROOT / "data/sample/stock.csv"))

jsonschema = pytest.importorskip("jsonschema")
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "streaming/producers"))
import event_generator as gen  # noqa: E402


class CapturingProducer:
    def __init__(self):
        self.sent = []

    def send(self, topic, key, value):
        self.sent.append((topic, key, value))

    def flush(self):
        raise StopIteration  # leave the infinite loop after one round


def schemas():
    return {p.name.split(".")[0]: json.loads(p.read_text()) for p in (ROOT / "contracts/events").glob("*.schema.json")}


def test_generated_events_match_the_contracts(monkeypatch):
    sent = []
    # 0.05: payment failed, cart abandoned, delivery sent / 0.5: payment ok -> stock event, checkout
    for forced in (0.05, 0.5):
        producer = CapturingProducer()
        monkeypatch.setattr(gen, "producer", lambda: producer)
        monkeypatch.setattr(gen.random, "random", lambda: forced)
        with pytest.raises(StopIteration):
            gen.main()
        sent += producer.sent
    contracts = schemas()
    topics = set()
    for topic, key, value in sent:
        jsonschema.validate(value, contracts[topic])
        assert key == str(value[contracts[topic]["x-kafka-key"]])
        topics.add(topic)
    assert topics == {"orders", "payments", "stock", "clicks", "deliveries"}
