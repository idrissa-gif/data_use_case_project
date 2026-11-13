SET ROLE inventory_svc;
SET search_path = inventory;

CREATE TABLE warehouses (
    id              SERIAL PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    city            TEXT NOT NULL,
    capacity_units  INTEGER NOT NULL CHECK (capacity_units > 0)
);

-- product_id points to the MongoDB catalog; no cross-store foreign key, checked in code.
CREATE TABLE stock (
    product_id    TEXT    NOT NULL,
    warehouse_id  INTEGER NOT NULL REFERENCES warehouses(id),
    quantity      INTEGER NOT NULL CHECK (quantity >= 0),
    reserved      INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 20 CHECK (reorder_level >= 0),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (product_id, warehouse_id),
    CHECK (reserved <= quantity)
);
CREATE INDEX idx_stock_warehouse ON stock (warehouse_id);
CREATE INDEX idx_stock_low ON stock ((quantity - reserved)) WHERE (quantity - reserved) < 50;

-- One row per (order, product): makes reserve/release idempotent and the Saga compensation exact.
CREATE TABLE reservations (
    order_id      TEXT    NOT NULL,
    product_id    TEXT    NOT NULL,
    warehouse_id  INTEGER NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    status        TEXT    NOT NULL DEFAULT 'reserved' CHECK (status IN ('reserved','released','committed')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (order_id, product_id),
    FOREIGN KEY (product_id, warehouse_id) REFERENCES stock (product_id, warehouse_id)
);

CREATE VIEW warehouse_fill AS
SELECT w.id AS warehouse_id, w.name, w.capacity_units,
       COALESCE(SUM(s.quantity), 0) AS units_stored,
       ROUND(100.0 * COALESCE(SUM(s.quantity), 0) / w.capacity_units, 1) AS fill_rate_pct,
       CASE WHEN COALESCE(SUM(s.quantity), 0) * 100.0 / w.capacity_units > 90
            THEN 'saturation' ELSE 'normal' END AS status
FROM warehouses w LEFT JOIN stock s ON s.warehouse_id = w.id
GROUP BY w.id;

GRANT SELECT ON stock TO streaming_svc;
GRANT SELECT ON warehouse_fill TO streaming_svc;
RESET ROLE;
