SET ROLE orders_svc;
SET search_path = orders;

CREATE TABLE customers (
    id          BIGSERIAL PRIMARY KEY,
    email       TEXT NOT NULL UNIQUE,
    full_name   TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Partitioned by month: old months can be detached/archived, queries on a date range only scan the relevant partitions.
CREATE TABLE orders (
    id            TEXT        NOT NULL,
    customer_id   BIGINT      NOT NULL REFERENCES customers(id),
    status        TEXT        NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','paid','preparing','payment_failed','delivered','cancelled')),
    total_cents   BIGINT      NOT NULL CHECK (total_cents >= 0),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE orders_default PARTITION OF orders DEFAULT;

CREATE OR REPLACE FUNCTION create_month_partition(y INT, m INT) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    start_d DATE := make_date(y, m, 1);
    end_d   DATE := (start_d + INTERVAL '1 month')::date;
    pname   TEXT := format('orders_%s_%s', y, lpad(m::text, 2, '0'));
BEGIN
    EXECUTE format('CREATE TABLE IF NOT EXISTS %I PARTITION OF orders FOR VALUES FROM (%L) TO (%L)',
                   pname, start_d, end_d);
END $$;

SELECT create_month_partition(EXTRACT(YEAR FROM d)::int, EXTRACT(MONTH FROM d)::int)
FROM generate_series(date_trunc('month', now()) - INTERVAL '13 months',
                     date_trunc('month', now()) + INTERVAL '2 months', INTERVAL '1 month') AS d;

CREATE INDEX idx_orders_customer ON orders (customer_id, created_at DESC);
CREATE INDEX idx_orders_status   ON orders (status, created_at DESC);

CREATE TABLE order_items (
    order_id      TEXT    NOT NULL,
    line_no       INTEGER NOT NULL,
    product_id    TEXT    NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_cents    BIGINT  NOT NULL CHECK (unit_cents >= 0),
    PRIMARY KEY (order_id, line_no)
);
CREATE INDEX idx_items_product ON order_items (product_id);

-- Same Idempotency-Key twice => same order, stock reserved once.
CREATE TABLE idempotency_keys (
    key         TEXT PRIMARY KEY,
    order_id    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
GRANT SELECT ON orders, order_items TO streaming_svc;
RESET ROLE;
