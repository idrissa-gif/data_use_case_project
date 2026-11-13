SET ROLE streaming_svc;
SET search_path = analytics;

-- Written by the Spark Structured Streaming jobs, read by the services through the API.
CREATE TABLE alerts (
    id          BIGSERIAL PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('stock_out_risk','payment_failure','order_spike','abandoned_cart','warehouse_saturation')),
    severity    TEXT NOT NULL DEFAULT 'warning',
    subject     TEXT NOT NULL,
    detail      JSONB NOT NULL DEFAULT '{}',
    window_start TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (kind, subject, window_start)   -- re-processing the same window never duplicates an alert (exactly-once effect)
);
CREATE INDEX idx_alerts_recent ON alerts (created_at DESC);

CREATE TABLE orders_window_stats (
    window_start  TIMESTAMPTZ PRIMARY KEY,
    window_end    TIMESTAMPTZ NOT NULL,
    orders_count  INTEGER NOT NULL,
    revenue_cents BIGINT  NOT NULL,
    failed_payments INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE stock_projection (
    product_id      TEXT NOT NULL,
    warehouse_id    INTEGER NOT NULL,
    window_start    TIMESTAMPTZ NOT NULL,
    sales_per_min   NUMERIC NOT NULL,
    stock_left      INTEGER NOT NULL,
    minutes_to_zero NUMERIC,
    PRIMARY KEY (product_id, warehouse_id, window_start)
);
GRANT SELECT ON alerts, orders_window_stats, stock_projection TO orders_svc, inventory_svc;
RESET ROLE;
