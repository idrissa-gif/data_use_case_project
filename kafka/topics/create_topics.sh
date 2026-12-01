#!/bin/bash
# Create topics idempotently. Keyed by warehouse_id (stock, deliveries) or order_id (orders, payments) to keep per-key ordering.
set -euo pipefail
BS="${KAFKA_BOOTSTRAP:-kafka:9092}"
KT=/opt/kafka/bin/kafka-topics.sh
for t in clicks orders payments stock deliveries; do
  $KT --bootstrap-server "$BS" --create --if-not-exists --topic "$t" --partitions 3 --replication-factor 1 \
      --config retention.ms=604800000
done
$KT --bootstrap-server "$BS" --create --if-not-exists --topic dead-letter --partitions 1 --replication-factor 1
$KT --bootstrap-server "$BS" --list
