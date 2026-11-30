# Contracts

Contracts are written and reviewed before the code that implements them, and CI fails when the code and
the contract stop matching.

| Contract | Kind | Location | Guarded by |
|---|---|---|---|
| auth | OpenAPI 3.1 | [`services/auth/contracts/openapi.yaml`](../services/auth/contracts/openapi.yaml) | `services/auth/tests/test_contract.py` |
| orders | OpenAPI 3.1 | [`services/orders/contracts/openapi.yaml`](../services/orders/contracts/openapi.yaml) | `services/orders/tests/test_contract.py` |
| inventory | OpenAPI 3.1 | [`services/inventory/contracts/openapi.yaml`](../services/inventory/contracts/openapi.yaml) | `services/inventory/tests/test_contract.py` |
| payments | OpenAPI 3.1 | [`services/payments/contracts/openapi.yaml`](../services/payments/contracts/openapi.yaml) | `services/payments/tests/test_contract.py` |
| catalog | GraphQL SDL | [`services/catalog/contracts/schema.graphql`](../services/catalog/contracts/schema.graphql) | `services/catalog/tests/test_catalog.py` |
| Kafka events | JSON Schema 2020-12 | [`contracts/events/`](events/) | `streaming/tests/test_event_contracts.py` |

Each OpenAPI file lives next to its service (a service and its contract are versioned together) and is also
served live through the gateway, e.g. `http://localhost:8000/v1/orders/docs`.

## API rules

- Versioned paths: everything is under `/v1`. A breaking change means `/v2`, both run side by side.
- Prices are integers in cents (`*_cents`), never floats.
- Errors share one format in every service:
  `{"error": {"code": "insufficient_stock", "message": "...", "details": {...}, "request_id": "..."}}`.
  GraphQL errors carry the same `code` in `errors[].extensions.code`.
- `401` = no or invalid token (gateway or service), `403` = valid token but role not allowed.
- `POST /v1/orders` requires an `Idempotency-Key` header: the same key always returns the same order.

## Kafka topics

| Topic | Key | Partitions | Producers | Consumers |
|---|---|---|---|---|
| `orders` | `order_id` | 3 | orders service, event generator | Spark `orders_window`, lakehouse raw |
| `payments` | `order_id` | 3 | payments service, event generator | Spark `orders_window`, lakehouse raw |
| `stock` | `warehouse_id` | 3 | inventory service, event generator | Spark `stock_alerts`, lakehouse raw |
| `clicks` | `session_id` | 3 | event generator | Spark `abandoned_cart`, lakehouse raw |
| `deliveries` | `warehouse_id` | 3 | event generator | lakehouse raw |
| `dead-letter` | – | 1 | – | malformed events kept for inspection |

The key keeps all events of one order / warehouse / session in the same partition, so they are read in order.
Every event has a unique `event_id` (consumers de-duplicate on it) and an event time `ts` (windows and
watermarks use it, not the arrival time). Evolution rule: add optional fields only; renaming or removing a
field needs a new topic version.
