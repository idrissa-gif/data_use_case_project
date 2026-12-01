"""staging -> curated: automatic quality checks; valid rows go to curated, rejects are set aside with a reason."""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common import ZONES, spark_session  # noqa: E402
from quality.checks import run_checks  # noqa: E402

spark = spark_session("staging-to-curated")
S, C = ZONES["staging"], ZONES["curated"]

# name -> (business key, not-null columns, sanity rules)
DATASETS = {
    "orders_orders": (["id"], ["id", "customer_id", "status", "total_cents", "created_at"],
                      {"total_non_negative": "total_cents >= 0",
                       "status_known": "status IN ('pending','paid','preparing','payment_failed','delivered','cancelled')"}),
    "orders_order_items": (["order_id", "line_no"], ["order_id", "product_id", "quantity", "unit_cents"],
                           {"qty_positive": "quantity > 0", "price_non_negative": "unit_cents >= 0"}),
    "inventory_stock": (["product_id", "warehouse_id"], ["product_id", "warehouse_id", "quantity"],
                        {"qty_non_negative": "quantity >= 0", "reserved_le_quantity": "reserved <= quantity"}),
    "inventory_warehouses": (["id"], ["id", "name", "capacity_units"], {"capacity_positive": "capacity_units > 0"}),
    "payments_payments": (["id"], ["id", "order_id", "amount_cents", "status"], {"amount_positive": "amount_cents > 0"}),
    "catalog_products": (["product_id"], ["product_id", "name", "category", "price_cents"], {"price_non_negative": "price_cents >= 0"}),
    "events_orders": (["event_id"], ["event_id", "order_id", "event_ts", "total_cents"], {"total_non_negative": "total_cents >= 0"}),
    "events_payments": (["event_id"], ["event_id", "order_id", "event_ts", "status"],
                        {"amount_positive": "amount_cents > 0", "status_known": "status IN ('paid','failed')"}),
    "events_stock": (["event_id"], ["event_id", "product_id", "warehouse_id", "event_ts"], {"delta_sane": "abs(delta) <= 1000"}),
    "events_deliveries": (["event_id"], ["event_id", "warehouse_id", "event_ts"], {"units_positive": "units > 0"}),
    "events_clicks": (["event_id"], ["event_id", "session_id", "event_ts"], {"action_known": "action IN ('view','add_to_cart','checkout')"}),
}
# staging tables written without an ingested_at column get one so the dedup ordering is deterministic
reports = []
for name, (key, not_null, rules) in DATASETS.items():
    df = spark.read.format("delta").load(f"{S}/{name}")
    if "ingested_at" not in df.columns:
        df = df.withColumn("ingested_at", F.current_timestamp())
    valid, rejected, rep = run_checks(df, name, key, not_null, rules)
    valid.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{C}/{name}")
    if rep["rejected"]:
        rejected.write.format("delta").mode("append").option("mergeSchema", "true").save(f"{C}/_rejects/{name}")
    reports.append(rep)
    print(f"[curated] {name}: {rep}")

# quality report persisted next to the data (also printed above, copied to docs/reports by `make lake-report`)
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
spark.createDataFrame([(json.dumps(reports),)], ["report"]).coalesce(1).write.mode("overwrite").text(f"{C}/_quality_reports/{stamp}")
