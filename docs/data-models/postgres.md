# PostgreSQL data model

Database `market`, one schema and one role per owner. DDL: `db/postgres/schemas/<schema>/01_*.sql`, roles and grants:
`db/postgres/init/01_roles_schemas.sh`, seed: `db/postgres/seeds/seed.sql` (UCI Online Retail II sample).
All amounts are `BIGINT` cents. No foreign key crosses a schema.

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    IDEMPOTENCY_KEYS }o--|| ORDERS : replays
    WAREHOUSES ||--o{ STOCK : holds
    STOCK ||--o{ RESERVATIONS : "reserved by"
    CUSTOMERS {
        bigserial id PK
        text email UK
        text full_name
    }
    ORDERS {
        text id PK
        timestamptz created_at PK
        bigint customer_id FK
        text status
        bigint total_cents
    }
    ORDER_ITEMS {
        text order_id PK
        int line_no PK
        text product_id
        int quantity
        bigint unit_cents
    }
    IDEMPOTENCY_KEYS {
        text key PK
        text order_id
    }
    WAREHOUSES {
        serial id PK
        text name UK
        text city
        int capacity_units
    }
    STOCK {
        text product_id PK
        int warehouse_id PK
        int quantity
        int reserved
        int reorder_level
    }
    RESERVATIONS {
        text order_id PK
        text product_id PK
        int warehouse_id
        int quantity
        text status
    }
```

## Schema `orders` (role `orders_svc`)

| Table | Key | Notes |
|---|---|---|
| `customers` | `id` | `email` unique – PII, never returned by the API |
| `orders` | `(id, created_at)` | **partitioned by month** on `created_at` (+ default partition); status ∈ pending, paid, preparing, payment_failed, delivered, cancelled; indexes `(customer_id, created_at DESC)`, `(status, created_at DESC)` |
| `order_items` | `(order_id, line_no)` | `product_id` refers to the catalog (checked through the catalog API); index on `product_id` |
| `idempotency_keys` | `key` | written in the same transaction as the order: same key ⇒ same order |

## Schema `inventory` (role `inventory_svc`)

| Object | Key | Notes |
|---|---|---|
| `warehouses` | `id` | 4 warehouses, capacities calibrated by the seed (WH-Marseille ≈ 93 % to demo saturation) |
| `stock` | `(product_id, warehouse_id)` | `CHECK (quantity >= 0)`, `CHECK (reserved <= quantity)`; partial index on low stock |
| `reservations` | `(order_id, product_id)` | status reserved → committed or released; makes the Saga steps idempotent |
| view `warehouse_fill` | – | units stored / capacity, `saturation` above 90 % |

## Schema `payments` (role `payments_svc`)

| Table | Key | Notes |
|---|---|---|
| `payments` | `id` | status ∈ paid, failed, refunded; `reason` (e.g. `amount_over_limit`); **unique `(order_id) WHERE status = 'paid'`** – an order can never be charged twice |

## Schema `auth` (role `auth_svc`)

| Table | Key | Notes |
|---|---|---|
| `users` | `id` | `username` unique, bcrypt `password_hash`, `role` CHECK in the five roles, `active` flag |

## Schema `analytics` (role `streaming_svc`, read-only for `orders_svc` / `inventory_svc`)

| Table | Key | Written by |
|---|---|---|
| `alerts` | `id`, unique `(kind, subject, window_start)` | all streaming jobs – the unique key makes re-processing idempotent |
| `orders_window_stats` | `window_start` | `orders_window` (1-min tumbling windows) |
| `stock_projection` | `(product_id, warehouse_id, window_start)` | `stock_alerts` (sales/min, stock left, minutes to zero) |

## Operations

- `make explain` – EXPLAIN with and without the customer index, and partition pruning on a date range.
- `make backup` – `pg_dump -Fc`, restore into a scratch database, compare row counts.
