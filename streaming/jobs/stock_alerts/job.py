"""Stock-out prevention (main real-time use case).

Sliding window (5 min, slide 1 min) of units sold per product/warehouse from the `stock` topic.
Each micro-batch joins the sales velocity with the remaining stock read from PostgreSQL and projects
the time to zero. Alerts: stock_out_risk (< PROJECTION_MIN minutes left or below reorder level) and
warehouse_saturation (fill rate > 90 %).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common.spark_common import (PG_PASSWORD, PG_URL, PG_USER, _execute, checkpoint, pg_read,  # noqa: E402
                                 read_topic, spark_session, upsert)

PROJECTION_MIN = float(os.getenv("STOCK_PROJECTION_MINUTES", "120"))
WINDOW_MIN = 5

spark = spark_session("stock-alerts")

sales = (read_topic(spark, "stock").where(F.col("delta") < 0)
         .withWatermark("event_ts", "2 minutes")
         .dropDuplicates(["event_id"])
         .groupBy(F.window("event_ts", f"{WINDOW_MIN} minutes", "1 minute").alias("w"), "product_id", "warehouse_id")
         .agg((-F.sum("delta")).alias("units_sold")))


def stage_alerts(df):
    (df.write.format("jdbc").option("url", PG_URL).option("user", PG_USER).option("password", PG_PASSWORD)
       .option("driver", "org.postgresql.Driver").option("dbtable", "analytics._stg_alerts").mode("overwrite").save())
    _execute(spark, "INSERT INTO analytics.alerts (kind, severity, subject, detail, window_start) "
                    "SELECT kind, severity, subject, detail::jsonb, window_start FROM analytics._stg_alerts "
                    "ON CONFLICT (kind, subject, window_start) DO NOTHING")


def process(df, batch_id):
    if df.rdd.isEmpty():
        return
    stock = pg_read(spark, "SELECT product_id, warehouse_id, quantity - reserved AS stock_left, reorder_level "
                           "FROM inventory.stock")
    proj = (df.select(F.col("w.start").alias("window_start"), "product_id", "warehouse_id",
                      (F.col("units_sold") / WINDOW_MIN).alias("sales_per_min"))
            .join(stock, ["product_id", "warehouse_id"])
            .withColumn("minutes_to_zero",
                        F.when(F.col("sales_per_min") > 0, F.col("stock_left") / F.col("sales_per_min"))))
    upsert(spark, proj.select("product_id", "warehouse_id", "window_start",
                              F.col("sales_per_min").cast("decimal(12,4)"), F.col("stock_left").cast("int"),
                              F.col("minutes_to_zero").cast("decimal(12,2)")),
           "stock_projection", ["product_id", "warehouse_id", "window_start"])

    risky = proj.where((F.col("minutes_to_zero") < PROJECTION_MIN) | (F.col("stock_left") <= F.col("reorder_level")))
    alerts = risky.select(
        F.lit("stock_out_risk").alias("kind"),
        F.when(F.col("stock_left") <= F.col("reorder_level"), "critical").otherwise("warning").alias("severity"),
        F.concat_ws("/", "product_id", F.col("warehouse_id").cast("string")).alias("subject"),
        F.to_json(F.struct("stock_left", "sales_per_min", "minutes_to_zero")).alias("detail"),
        "window_start")
    if not alerts.rdd.isEmpty():
        stage_alerts(alerts)

    sat = pg_read(spark, "SELECT warehouse_id, fill_rate_pct FROM inventory.warehouse_fill WHERE status = 'saturation'")
    if not sat.rdd.isEmpty():
        stage_alerts(sat.select(
            F.lit("warehouse_saturation").alias("kind"), F.lit("warning").alias("severity"),
            F.concat(F.lit("WH-"), F.col("warehouse_id").cast("string")).alias("subject"),
            F.to_json(F.struct("fill_rate_pct")).alias("detail"),
            F.date_trunc("hour", F.current_timestamp()).alias("window_start")))


(sales.writeStream.outputMode("update").foreachBatch(process)
 .option("checkpointLocation", checkpoint("stock_alerts")).start().awaitTermination())
