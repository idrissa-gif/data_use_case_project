"""Best-effort Kafka publisher for domain events (contracts in contracts/events/).

The database is the source of truth: if Kafka is down the request still succeeds and the
failure is logged and counted (events_publish_failed_total), it is never surfaced to the caller.
"""
import json
import logging
import time
import uuid
from datetime import datetime, timezone

from prometheus_client import Counter

from app.core.config import get_settings

log = logging.getLogger(__name__)
PUBLISHED = Counter("events_published_total", "Domain events sent to Kafka", ["topic"])
FAILED = Counter("events_publish_failed_total", "Domain events that could not be sent", ["topic"])


class EventPublisher:
    def __init__(self, bootstrap: str):
        self.bootstrap = bootstrap
        self._producer = None
        self._retry_at = 0.0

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

    def publish(self, topic: str, key: str, payload: dict) -> None:
        event = {"event_id": str(uuid.uuid4()), "ts": datetime.now(timezone.utc).isoformat(), **payload}
        producer = self._get_producer()
        if producer is None:
            FAILED.labels(topic).inc()
            return
        try:
            producer.send(topic, key=key, value=event)
            PUBLISHED.labels(topic).inc()
        except Exception as exc:
            FAILED.labels(topic).inc()
            log.warning("could not publish to %s: %r", topic, exc)


_publisher: EventPublisher | None = None


def get_publisher() -> EventPublisher:
    global _publisher
    if _publisher is None:
        _publisher = EventPublisher(get_settings().kafka_bootstrap)
    return _publisher
