# Technical architecture

Diagram: [`architecture.png`](architecture.png) (source [`architecture.svg`](architecture.svg)); the Mermaid views
are in the root README. Decisions: [`docs/adr/`](../adr/).

## Components and responsibilities

| Layer | Component | Responsibility | Folder |
|---|---|---|---|
| Sources | event generator | replays real baskets (UCI Online Retail II) as clicks, orders, payments, stock, deliveries | `streaming/producers` |
| Ingestion | Kafka (KRaft) | event backbone, 5 topics + dead-letter | `kafka/` |
| Streaming | Spark Structured Streaming (3 jobs) | stock-out projection, order windows, abandoned carts → `analytics.*` | `streaming/jobs` |
| OLTP | PostgreSQL 16 | orders, inventory, payments, auth, analytics schemas | `db/postgres` |
| OLTP | MongoDB 7 | product catalog | `db/mongo` |
| Lakehouse | MinIO + Delta Lake + Spark batch | raw → staging → curated → consumption, quality checks, time travel | `lakehouse/` |
| Services | auth, orders, inventory, payments (REST), catalog (GraphQL) | FastAPI, one schema each | `services/` |
| Gateway | Kong 3.7 (DB-less) | JWT, rate limiting, CORS, request ids, metrics, `/v1` routing | `gateway/kong` |
| UI | React + nginx | 5 tabs, calls only the gateway | `frontend/` |
| Observability | OTel collector, Jaeger, Prometheus, Grafana | traces, metrics, alert rules, dashboard | `observability/` |

## Inside a service

Same layout in every Python service (the teacher's reference structure):

```
services/<name>/
  requirements.txt, requirements-dev.txt, Dockerfile, .env.example
  contracts/        OpenAPI (or GraphQL) contract, checked against the code by a test
  app/
    main.py         FastAPI app: routers, error handlers, metrics, tracing
    routers/        HTTP endpoints (+ deps.py: dependency injection)
    schemas/        Pydantic input/output models (DTO)
    services/       business logic (Saga, reservations, payment rules…)
    clients/        calls to other services, with timeout, retries and circuit breaker
    repositories/   database access
    models/         SQLAlchemy tables (entities)
    security/       JWT verification and role checks (401 / 403)
    core/           configuration from the environment, DB session, logs, metrics, traces, Kafka publisher
    exceptions/     business errors and the common error format
  tests/            pytest: business logic with in-memory fakes, endpoints, contract
```

The services are independent: each one has its own copy of the small `security/`, `exceptions/` and `core/`
modules rather than a shared library, so it can be built, versioned and deployed alone.

## Order Saga (orchestrated by the orders service)

1. Same `Idempotency-Key` already seen → return that order.
2. Price every line with the catalog (`productsByIds`).
3. Insert the order `pending` + lines + idempotency key (one transaction).
4. `inventory` reserve, all-or-nothing (row locks, `CHECK reserved <= quantity`). Failure → order `cancelled`, 409/503.
5. `payments` charge. Refused → `inventory` release (compensation) → `payment_failed`. Payments down → release → `cancelled`, 503.
6. `inventory` commit (units leave the stock, `stock` event) → `paid`; `orders` event published.

Every downstream call is idempotent per `order_id`, which makes the retries of the HTTP clients safe. The clients
fail fast (circuit breaker, 5 failures → open 30 s) instead of piling up requests on a service that is down.

## Resilience summary

| Failure | Behaviour |
|---|---|
| payments or inventory down | 503 after bounded retries; reserved stock is released; breaker opens; alert `CircuitBreakerOpen` |
| Kafka down | requests unaffected (events sent from a background thread), `events_publish_failed_total` grows, alert `EventPublishFailures` |
| duplicate POST (retry, double click) | same order returned thanks to the idempotency key |
| two orders for the last unit | row lock: one gets the unit, the other gets 409 |
| Spark job crash | restarts from its checkpoint; idempotent sinks avoid duplicate alerts |
| service container recreated (new IP) | Kong re-resolves DNS every 5 s |

## Observability

- Metrics: every service exposes `/metrics` (request rate, errors, latency histograms + business counters:
  `orders_total`, `payments_total`, `stock_reservations_total`, `saga_compensations_total`,
  `circuit_breaker_open`, `events_published_total`). Kong and Kafka exporters too.
- Traces: OpenTelemetry SDK in each service → collector → Jaeger; HTTP calls between services carry the trace
  context, so one order shows as one trace across orders, catalog, inventory and payments.
- Logs: one line per event with the service name; the gateway's `X-Request-ID` is returned and logged.
- Alerts: `observability/alerting/rules.yml` (service down, 5xx ratio, p95 latency, payment failures, open
  breakers, Kafka down / silent topics, event publish failures). Dashboard: Grafana « Market – platform overview ».

## Security

See [`docs/rbac-matrix.md`](../rbac-matrix.md). In short: JWT checked by the gateway and again by each service,
role checks per endpoint, one database role per service, secrets only in `.env`, the gateway refuses to start
with a weak or missing JWT secret, PII pseudonymised in the lakehouse, login rate limited, CSP headers on the UI.
