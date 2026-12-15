-- Shop customers sign up themselves: a new role and a display name on auth.users.
-- Run once on a database created before this change (fresh installs already have it):
--   docker compose exec -T postgres psql -U "$POSTGRES_ADMIN_USER" -d market < db/postgres/migrations/001_customer_accounts.sql
SET ROLE auth_svc;
ALTER TABLE auth.users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE auth.users ADD CONSTRAINT users_role_check
    CHECK (role IN ('admin','catalog_manager','analyst','logistics','service_account','customer'));
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS full_name TEXT;
RESET ROLE;
