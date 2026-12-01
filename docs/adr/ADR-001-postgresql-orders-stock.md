# ADR-001 – PostgreSQL for orders, stock, payments and users

- Status: accepted
- Scope: Volet 1 (OLTP storage), Volet 3 (services)

## Context

Orders, stock reservations and payments must never disagree: selling a unit twice, or charging an order whose
stock was released, directly costs money. Two orders can target the last unit of a product at the same time.
The data is relational (an order has lines, a stock line belongs to a warehouse) and the analysts need ad-hoc
SQL. Each microservice must own its data.

## Decision

- One PostgreSQL 16 instance, **one schema and one login role per service** (`orders`, `inventory`, `payments`,
  `auth`, plus `analytics` for the streaming jobs). A role can only use its own schema; read access across
  schemas is granted explicitly and read-only (`lake_ro` for the lakehouse, `streaming_svc` on stock).
- **No foreign key across services**: `product_id` and `order_id` are validated in code through the owning
  service's API. Inside a service, constraints do the work (`CHECK (reserved <= quantity)`,
  `UNIQUE (order_id) WHERE status = 'paid'`, primary key `(order_id, product_id)` on reservations).
- Concurrency on stock: `SELECT … FOR UPDATE` on the product lines, always locked in `product_id` order so two
  orders cannot deadlock; the reservation is all-or-nothing in one transaction.
- `orders.orders` is **range-partitioned by month** on `created_at` (old months can be detached and archived,
  date-range queries only scan the relevant partitions – see `make explain`).
- Prices are integers in cents everywhere.
- Backups: `pg_dump -Fc`, verified by an automatic restore into a scratch database (`make backup`).

## Consequences

- Strong consistency (ACID) where it matters; the Saga across services (ADR in the README: order flow) only has
  to deal with *service* failures, not with lost updates inside a service.
- One instance is a single point of failure at this scale; the schema-per-service split means a service can be
  moved to its own instance later without changing its code (only `POSTGRES_HOST`).
- Cross-service reporting is not done with SQL joins in OLTP but in the lakehouse (ADR-003).

## Alternatives considered

- *One database per service on separate instances*: cleaner isolation, too heavy for the project hardware.
- *MongoDB for everything*: multi-document transactions exist but row locks + CHECK constraints are simpler and
  better understood for stock counters.
