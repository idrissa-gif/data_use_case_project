"""raw -> staging: parse, type, de-duplicate on event/row ids, pseudonymise PII (customer email -> code)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common import PII_SALT, ZONES, spark_session  # noqa: E402

spark = spark_session("raw-to-staging")
R, S = ZONES["raw"], ZONES["staging"]


def write(df, name):
    df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{S}/{name}")
    print(f"[staging] {name}: {df.count()} rows")


# PII: the email is replaced by a salted SHA-256 code; the clear value never leaves the raw zone's batch snapshot.
cust = spark.read.format("delta").load(f"{R}/batch/orders_customers")
write(cust.withColumn("customer_code", F.sha2(F.concat(F.lit(PII_SALT), F.lower("email")), 256))
          .drop("email", "full_name")
          .dropDuplicates(["id"]), "customers")

for t in ("orders_orders", "orders_order_items", "inventory_warehouses", "inventory_stock", "payments_payments",
          "catalog_products"):
    write(spark.read.format("delta").load(f"{R}/batch/{t}"), t)

def stream_topic(topic, schema_ddl):
    raw = spark.read.format("delta").load(f"{R}/stream/{topic}")
    parsed = (raw.select(F.from_json("payload", schema_ddl).alias("e"), "ingested_at").select("e.*", "ingested_at")
              .where(F.col("event_id").isNotNull()).withColumn("event_ts", F.to_timestamp("ts")).drop("ts"))
    return parsed.dropDuplicates(["event_id"])


write(stream_topic("orders", "event_id STRING, ts STRING, order_id STRING, customer_id INT, "
                             "items ARRAY<STRUCT<product_id:STRING,warehouse_id:INT,quantity:INT,unit_cents:BIGINT>>, total_cents BIGINT"),
      "events_orders")
write(stream_topic("payments", "event_id STRING, ts STRING, order_id STRING, amount_cents BIGINT, status STRING"), "events_payments")
write(stream_topic("stock", "event_id STRING, ts STRING, warehouse_id INT, product_id STRING, delta INT"), "events_stock")
write(stream_topic("deliveries", "event_id STRING, ts STRING, warehouse_id INT, kind STRING, units INT"), "events_deliveries")
write(stream_topic("clicks", "event_id STRING, ts STRING, session_id STRING, user_id INT, product_id STRING, action STRING"), "events_clicks")
