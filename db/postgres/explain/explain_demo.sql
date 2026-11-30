-- EXPLAIN before / after an index and partition pruning. Run: psql -U postgres -d market -f this_file
\set ON_ERROR_STOP on
SET ROLE orders_svc;
SET search_path = orders;

-- Load enough rows for the planner to care.
-- Customer ids come from the real dataset (e.g. 12347), so spread the rows over 25 existing customers.
WITH c AS (SELECT array_agg(id) AS ids FROM (SELECT id FROM customers ORDER BY id LIMIT 25) t)
INSERT INTO orders (id, customer_id, status, total_cents, created_at)
SELECT 'ORD-BULK-' || g, c.ids[1 + g % 25], (ARRAY['paid','delivered','payment_failed'])[1 + g % 3],
       1000 + g % 9000, now() - (random() * interval '150 days')
FROM generate_series(1, 200000) g, c ON CONFLICT DO NOTHING;
SELECT id AS cid FROM customers ORDER BY id OFFSET 6 LIMIT 1 \gset
ANALYZE orders;

\echo '=== 1. Customer history WITHOUT index (seq scan) ==='
DROP INDEX IF EXISTS idx_orders_customer;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) SELECT * FROM orders WHERE customer_id = :cid ORDER BY created_at DESC LIMIT 20;

\echo '=== 2. Same query WITH index (customer_id, created_at DESC) ==='
CREATE INDEX idx_orders_customer ON orders (customer_id, created_at DESC);
ANALYZE orders;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) SELECT * FROM orders WHERE customer_id = :cid ORDER BY created_at DESC LIMIT 20;

\echo '=== 3. Partition pruning: only the current month partition is scanned ==='
EXPLAIN (COSTS OFF) SELECT count(*) FROM orders WHERE created_at >= date_trunc('month', now());

DELETE FROM orders WHERE id LIKE 'ORD-BULK-%';
RESET ROLE;
