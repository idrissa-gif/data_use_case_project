-- Demo data. Product ids P001..P030 match db/mongo/init/init.js.
SET ROLE inventory_svc;
INSERT INTO inventory.warehouses (name, city, capacity_units) VALUES
  ('WH-Paris', 'Paris', 1500), ('WH-Lyon', 'Lyon', 1200),
  ('WH-Lille', 'Lille', 1000), ('WH-Marseille', 'Marseille', 800);

-- 30 products spread over the warehouses; a few intentionally low to trigger stock-out alerts.
INSERT INTO inventory.stock (product_id, warehouse_id, quantity, reserved, reorder_level)
SELECT 'P' || lpad(g::text, 3, '0'),
       1 + (g % 4),
       CASE WHEN g IN (3, 11, 19) THEN 8 + g % 5 ELSE 60 + (g * 37) % 240 END,
       0, 20
FROM generate_series(1, 30) g;
-- Calibrate capacities so fill rates are realistic; WH-Marseille (id 4) sits at 93 % to demo the > 90 % alert.
UPDATE inventory.warehouses w
SET capacity_units = CEIL(s.total / t.target)
FROM (SELECT warehouse_id, SUM(quantity)::numeric AS total FROM inventory.stock GROUP BY warehouse_id) s,
     (VALUES (1, 0.62), (2, 0.55), (3, 0.71), (4, 0.93)) AS t(wid, target)
WHERE w.id = s.warehouse_id AND t.wid = w.id;
RESET ROLE;

SET ROLE orders_svc;
INSERT INTO orders.customers (email, full_name)
SELECT 'client' || g || '@example.com', 'Client ' || g FROM generate_series(1, 25) g;

INSERT INTO orders.orders (id, customer_id, status, total_cents, created_at)
SELECT 'ORD-SEED-' || lpad(g::text, 4, '0'),
       1 + (g % 25),
       (ARRAY['paid','preparing','delivered','payment_failed','paid'])[1 + g % 5],
       (1500 + (g * 937) % 18000),
       now() - (g || ' hours')::interval
FROM generate_series(1, 120) g;

INSERT INTO orders.order_items (order_id, line_no, product_id, quantity, unit_cents)
SELECT o.id, 1, 'P' || lpad((1 + (row_number() OVER ()) % 30)::text, 3, '0'), 1 + (row_number() OVER ()) % 3, o.total_cents
FROM orders.orders o WHERE o.id LIKE 'ORD-SEED-%';
RESET ROLE;
