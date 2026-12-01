# ADR-004 – Kafka + Spark Structured Streaming for real-time alerts

- Status: accepted
- Scope: Volet 4 (streaming), link with Volet 3 (services publish events)

## Context

The core goal is to **prevent stock-outs**: the platform must notice within minutes that a product sells faster
than its remaining stock allows, and also flag payment-failure waves, order spikes, abandoned carts and
saturated warehouses. Events come from several producers and must also land in the lakehouse.

## Decision

- **Kafka 3.8 (KRaft, no ZooKeeper)**, topics `orders`, `payments`, `stock`, `clicks`, `deliveries` (3 partitions,
  7-day retention) and `dead-letter`. Keys: `order_id`, `warehouse_id` or `session_id`, so the events of one
  entity stay ordered. Contracts: JSON Schema in `contracts/events/`.
- Producers: the services (orders, payments, inventory) publish domain events after their transaction commits,
  best-effort on a background thread (the database stays the source of truth; failures are counted in
  `events_publish_failed_total`). The event generator replays real baskets to simulate traffic.
- **Spark Structured Streaming** jobs, event-time based:
  - `stock_alerts`: sliding window 5 min / 1 min of units sold per product and warehouse, joined with the stock
    in PostgreSQL → minutes before stock-out → `stock_out_risk` alerts; fill rate > 90 % → `warehouse_saturation`.
  - `orders_window`: tumbling 1-min windows of orders, revenue and payment failures → `order_spike`,
    `payment_failure`.
  - `abandoned_cart`: session windows (30 min gap) with `add_to_cart` and no `checkout`.
- Late data: watermarks (1–2 min) bound the state; later events are dropped.
- Fault tolerance: offsets and state in checkpoints; sinks are idempotent (`INSERT … ON CONFLICT` on
  `(kind, subject, window_start)`), so re-processing after a crash gives an **exactly-once effect** even though
  Kafka → Spark is at-least-once. Events are de-duplicated on `event_id`.
- Results go to PostgreSQL schema `analytics`, read by the inventory/orders services (`/v1/alerts`,
  `/v1/inventory-projections`, `/v1/orders/stats`) and shown in the UI.

## Consequences

- Alerts arrive within about one window + watermark (≈ 2–3 minutes).
- Spark Structured Streaming does not commit consumer-group offsets to Kafka, so its lag is watched through
  topic offsets and job progress rather than `kafka_consumergroup_lag`.
- Adding a new alert is a new job writing to the same `analytics.alerts` table: the API and UI need no change.

## Alternatives considered

- *Kafka Streams / Flink*: Flink has finer state handling, but Spark is also used by the lakehouse: one engine.
- *Polling PostgreSQL*: no event time, no windows, and extra load on the OLTP database.
