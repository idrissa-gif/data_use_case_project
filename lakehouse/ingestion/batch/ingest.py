"""Batch ingestion: PostgreSQL tables + MongoDB catalog -> raw zone (Delta, full snapshot, append with batch_id)."""
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from pyspark.sql import functions as F  # noqa: E402

from common import ZONES, pg_read, spark_session  # noqa: E402

PG_TABLES = ["orders.customers", "orders.orders", "orders.order_items", "inventory.warehouses",
             "inventory.stock", "payments.payments"]
spark = spark_session("batch-ingest")
batch_id = uuid.uuid4().hex[:8]


def land(df, name):
    (df.withColumn("batch_id", F.lit(batch_id)).withColumn("ingested_at", F.current_timestamp())
       .write.format("delta").mode("append").save(f"{ZONES['raw']}/batch/{name}"))
    print(f"[raw] {name}: {df.count()} rows (batch {batch_id})")


for t in PG_TABLES:
    land(pg_read(spark, t), t.replace(".", "_"))

# MongoDB catalog: nested attributes kept as a JSON string in raw (schema-on-read).
from pymongo import MongoClient  # noqa: E402

# Read-only user scoped to the catalog database (created by db/mongo/init/init.js), not root.
uri = "mongodb://{u}:{p}@{h}:27017/?authSource=catalog".format(
    u=os.getenv("MONGO_LAKE_USER", "lake_ro"), p=os.environ["MONGO_LAKE_PASSWORD"], h=os.getenv("MONGO_HOST", "mongo"))
import json  # noqa: E402

docs = [{"product_id": d["product_id"], "name": d["name"], "category": d["category"],
         "price_cents": int(d["price_cents"]), "attributes": json.dumps(d.get("attributes", {}))}
        for d in MongoClient(uri).catalog.products.find({}, {"_id": 0, "created_at": 0})]
land(spark.createDataFrame(docs), "catalog_products")
