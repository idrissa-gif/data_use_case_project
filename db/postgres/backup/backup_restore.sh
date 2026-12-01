#!/usr/bin/env bash
# Backup + restore test: dump -> restore into a scratch database -> compare row counts.
# Usage: db/postgres/backup/backup_restore.sh   (run from the repo root, stack up)
set -euo pipefail
COMPOSE="${COMPOSE:-docker compose}"
STAMP=$(date +%Y%m%d_%H%M%S)
FILE="/backup/market_${STAMP}.dump"
PSQL="$COMPOSE exec -T postgres psql -U ${POSTGRES_ADMIN_USER:-postgres} -tA"

echo "1/4 dump -> $FILE"
$COMPOSE exec -T postgres pg_dump -U "${POSTGRES_ADMIN_USER:-postgres}" -Fc -d "${POSTGRES_DB:-market}" -f "$FILE"

echo "2/4 restore into scratch database market_restore"
$PSQL -d postgres -c "DROP DATABASE IF EXISTS market_restore" -c "CREATE DATABASE market_restore"
$COMPOSE exec -T postgres pg_restore -U "${POSTGRES_ADMIN_USER:-postgres}" -d market_restore --no-owner --role=postgres "$FILE" || true

echo "3/4 compare row counts"
fail=0
for t in orders.orders orders.customers orders.order_items inventory.stock inventory.warehouses; do
  a=$($PSQL -d "${POSTGRES_DB:-market}" -c "SELECT count(*) FROM $t")
  b=$($PSQL -d market_restore -c "SELECT count(*) FROM $t")
  printf '  %-22s source=%s restored=%s\n' "$t" "$a" "$b"
  [ "$a" = "$b" ] || fail=1
done

$PSQL -d postgres -c "DROP DATABASE market_restore" >/dev/null
[ $fail -eq 0 ] && echo "4/4 OK: restore verified" || { echo "4/4 FAILED"; exit 1; }
