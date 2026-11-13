"""curated -> consumption: business aggregates for BI / API consumers (Delta tables)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common import ZONES, spark_session  # noqa: E402

spark = spark_session("curated-to-consumption")
C, O = ZONES["curated"], ZONES["consumption"]
rd = lambda n: spark.read.format("delta").load(f"{C}/{n}")  # noqa: E731


def save(df, name):
    df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{O}/{name}")
    print(f"[consumption] {name}: {df.count()} rows")


orders = rd("orders_orders")
save(orders.where(F.col("status") != "payment_failed")
     .groupBy(F.to_date("created_at").alias("day"))
     .agg(F.count("*").alias("orders"), F.sum("total_cents").alias("revenue_cents"),
          F.round(F.avg("total_cents")).alias("avg_basket_cents")), "daily_sales")

stock, products = rd("inventory_stock"), rd("catalog_products")
save(stock.join(products, "product_id", "left")
     .select("product_id", "name", "category", "warehouse_id", "quantity", "reserved",
             (F.col("quantity") - F.col("reserved")).alias("available"),
             ((F.col("quantity") - F.col("reserved")) <= F.col("reorder_level")).alias("low_stock")), "stock_levels")

wh = rd("inventory_warehouses")
filled = stock.groupBy("warehouse_id").agg(F.sum("quantity").alias("units"))
save(wh.join(filled, wh.id == filled.warehouse_id, "left")
     .select(wh.id.alias("warehouse_id"), "name", "capacity_units", F.coalesce("units", F.lit(0)).alias("units"))
     .withColumn("fill_rate_pct", F.round(100 * F.col("units") / F.col("capacity_units"), 1))
     .withColumn("status", F.when(F.col("fill_rate_pct") > 90, "saturation").otherwise("normal")), "warehouse_fill")

items = rd("orders_order_items")
save(items.groupBy("product_id").agg(F.sum("quantity").alias("units_sold"))
     .join(products.select("product_id", "name", "category"), "product_id", "left")
     .orderBy(F.desc("units_sold")), "top_products")
