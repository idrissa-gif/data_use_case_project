"""Best-effort Kafka publisher for domain events (contracts in contracts/events/).

The database is the source of truth: if Kafka is down the request still succeeds and the
failure is logged and counted (events_publish_failed_total), it is never surfaced to the caller.
Sending happens on a background thread, so a slow or unreachable broker never adds latency to a request;
the backlog is bounded, extra events are dropped (and counted) rather than filling the memory.
"""
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from prometheus_client import Counter

from app.core.config import get_settings

log = logging.getLogger(__name__)
PUBLISHED = Counter("events_published_total", "Domain events sent to Kafka", ["topic"])
FAILED = Counter("events_publish_failed_total", "Domain events that could not be sent", ["topic"])
MAX_BACKLOG = 1000


class EventPublisher:
    def __init__(self, bootstrap: str):
        self.bootstrap = bootstrap
        self._producer = None
        self._retry_at = 0.0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kafka-publisher")
        self._backlog = 0
        self._lock = threading.Lock()

    def _get_producer(self):
        if self._producer is not None or not self.bootstrap or time.time() < self._retry_at:
            return self._producer
        try:
            from kafka import KafkaProducer
            self._producer = KafkaProducer(
                bootstrap_servers=self.bootstrap, api_version=(3, 5, 0), acks="all", linger_ms=10,
                max_block_ms=1000, value_serializer=lambda v: json.dumps(v).encode(),
                key_serializer=lambda k: k.encode())
        except Exception as exc:
            self._retry_at = time.time() + 30
            log.warning("Kafka unavailable, events disabled for 30s: %r", exc)
        return self._producer

    def _send(self, topic: str, key: str, event: dict) -> None:
        try:
            producer = self._get_producer()
            if producer is None:
                FAILED.labels(topic).inc()
                return
            producer.send(topic, key=key, value=event)
            PUBLISHED.labels(topic).inc()
        except Exception as exc:
            FAILED.labels(topic).inc()
            log.warning("could not publish to %s: %r", topic, exc)
        finally:
            with self._lock:
                self._backlog -= 1

    def publish(self, topic: str, key: str, payload: dict) -> None:
        event = {"event_id": str(uuid.uuid4()), "ts": datetime.now(timezone.utc).isoformat(), **payload}
        with self._lock:
            if self._backlog >= MAX_BACKLOG:
                FAILED.labels(topic).inc()
                return
            self._backlog += 1
        self._executor.submit(self._send, topic, key, event)


_publisher: EventPublisher | None = None


def get_publisher() -> EventPublisher:
    global _publisher
    if _publisher is None:
        _publisher = EventPublisher(get_settings().kafka_bootstrap)
    return _publisher
