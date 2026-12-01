#!/bin/bash
# One schema + one role per service. Passwords come from the environment, never from the repo.
set -euo pipefail

psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v orders_pw="$ORDERS_DB_PASSWORD" -v inventory_pw="$INVENTORY_DB_PASSWORD" \
  -v payments_pw="$PAYMENTS_DB_PASSWORD" -v auth_pw="$AUTH_DB_PASSWORD" \
  -v lake_pw="${LAKE_DB_PASSWORD:-$ORDERS_DB_PASSWORD}" -v streaming_pw="${STREAMING_DB_PASSWORD:-$ORDERS_DB_PASSWORD}" <<'SQL'
CREATE ROLE orders_svc    LOGIN PASSWORD :'orders_pw';
CREATE ROLE inventory_svc LOGIN PASSWORD :'inventory_pw';
CREATE ROLE payments_svc  LOGIN PASSWORD :'payments_pw';
CREATE ROLE auth_svc      LOGIN PASSWORD :'auth_pw';
CREATE ROLE streaming_svc LOGIN PASSWORD :'streaming_pw';
CREATE ROLE lake_ro       LOGIN PASSWORD :'lake_pw';   -- batch ingestion into the lakehouse: read-only

CREATE SCHEMA orders    AUTHORIZATION orders_svc;
CREATE SCHEMA inventory AUTHORIZATION inventory_svc;
CREATE SCHEMA payments  AUTHORIZATION payments_svc;
CREATE SCHEMA auth      AUTHORIZATION auth_svc;
CREATE SCHEMA analytics AUTHORIZATION streaming_svc;

-- Nobody can touch another service's schema.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER ROLE orders_svc    SET search_path = orders;
ALTER ROLE inventory_svc SET search_path = inventory;
ALTER ROLE payments_svc  SET search_path = payments;
ALTER ROLE auth_svc      SET search_path = auth;
ALTER ROLE streaming_svc SET search_path = analytics;

-- The streaming jobs only read stock levels (needed for stock-out projection).
GRANT USAGE ON SCHEMA inventory, orders TO streaming_svc;
-- Services read the analytics results (alerts, window stats) through a read-only grant.
GRANT USAGE ON SCHEMA analytics TO orders_svc, inventory_svc;
SQL

for f in /schemas/*/*.sql; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$f"
done

# Lakehouse batch ingestion gets read-only access to the tables it snapshots.
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
GRANT USAGE ON SCHEMA orders, inventory, payments TO lake_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA orders, inventory, payments TO lake_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE orders_svc IN SCHEMA orders GRANT SELECT ON TABLES TO lake_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE inventory_svc IN SCHEMA inventory GRANT SELECT ON TABLES TO lake_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE payments_svc IN SCHEMA payments GRANT SELECT ON TABLES TO lake_ro;
SQL

# Demo data (dev only)
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /seeds/seed.sql
