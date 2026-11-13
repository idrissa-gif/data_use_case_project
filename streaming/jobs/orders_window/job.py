"""Overview tab: orders / revenue per 1-minute tumbling window, plus payment-failure and order-spike alerts.

State: windowed aggregation with a 2-minute watermark (late events beyond that are dropped, bounding state).
Fault tolerance: Kafka offsets + state are checkpointed; the sink is idempotent (see spark_common.upsert).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common.spark_common import (PG_PASSWORD, PG_URL, PG_USER, _execute, checkpoint, read_topic,  # noqa: E402
                                 spark_session, upsert)

SPIKE_PER_WINDOW = int(os.getenv("ORDER_SPIKE_THRESHOLD", "60"))
FAIL_RATIO = float(os.getenv("PAYMENT_FAILURE_RATIO", "0.25"))

spark = spark_session("orders-window")

orders = (read_topic(spark, "orders").withWatermark("event_ts", "2 minutes")
          .dropDuplicates(["event_id"])
          .groupBy(F.window("event_ts", "1 minute").alias("w"))
          .agg(F.count("*").alias("orders_count"), F.sum("total_cents").alias("revenue_cents")))

payments = (read_topic(spark, "payments").withWatermark("event_ts", "2 minutes")
            .dropDuplicates(["event_id"])
            .groupBy(F.window("event_ts", "1 minute").alias("w"))
            .agg(F.sum(F.when(F.col("status") == "failed", 1).otherwise(0)).alias("failed_payments")))


def write_orders(df, batch_id):
    out = df.select(F.col("w.start").alias("window_start"), F.col("w.end").alias("window_end"),
                    F.col("orders_count").cast("int"), F.col("revenue_cents").cast("long"))
    # failed_payments is filled by the payments query, so it is not part of this upsert.
    upsert(spark, out, "orders_window_stats", ["window_start"])
    spikes = (out.where(F.col("orders_count") >= SPIKE_PER_WINDOW)
              .select(F.lit("order_spike").alias("kind"), F.lit("warning").alias("severity"),
                      F.lit("all").alias("subject"),
                      F.to_json(F.struct("orders_count")).alias("detail"), "window_start"))
    upsert_alerts(spikes)


def write_payments(df, batch_id):
    failed = df.select(F.col("w.start").alias("window_start"), F.col("failed_payments").cast("int"))
    if failed.rdd.isEmpty():
        return
    rows = failed.collect()
    for r in rows:
        _execute(spark, "UPDATE analytics.orders_window_stats SET failed_payments = %d WHERE window_start = '%s'"
                 % (r["failed_payments"], r["window_start"].isoformat()))
        # alert when failures dominate the window
        _execute(spark, """
            INSERT INTO analytics.alerts (kind, severity, subject, detail, window_start)
            SELECT 'payment_failure', 'critical', 'payments',
                   jsonb_build_object('failed', failed_payments, 'orders', orders_count), window_start
            FROM analytics.orders_window_stats
            WHERE window_start = '%s' AND orders_count >= 5
              AND failed_payments::numeric / orders_count >= %s
            ON CONFLICT DO NOTHING""" % (r["window_start"].isoformat(), FAIL_RATIO))


def upsert_alerts(df):
    if df.rdd.isEmpty():
        return
    df = df.withColumn("detail", F.col("detail").cast("string"))
    # detail is JSONB in the table; cast through a staged text column.
    (df.write.format("jdbc").option("url", PG_URL).option("user", PG_USER).option("password", PG_PASSWORD)
       .option("driver", "org.postgresql.Driver").option("dbtable", "analytics._stg_alerts").mode("overwrite").save())
    _execute(spark, "INSERT INTO analytics.alerts (kind, severity, subject, detail, window_start) "
                    "SELECT kind, severity, subject, detail::jsonb, window_start FROM analytics._stg_alerts "
                    "ON CONFLICT (kind, subject, window_start) DO NOTHING")


q1 = (orders.writeStream.outputMode("update").foreachBatch(write_orders)
      .option("checkpointLocation", checkpoint("orders_window_orders")).start())
q2 = (payments.writeStream.outputMode("update").foreachBatch(write_payments)
      .option("checkpointLocation", checkpoint("orders_window_payments")).start())
spark.streams.awaitAnyTermination()
