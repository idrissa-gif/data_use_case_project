"""Abandoned carts: a session with add_to_cart but no checkout.

Session window (gap 2 min) per session_id; in append mode a window is emitted only once the watermark
passes its end, i.e. when we are sure the session is over.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyspark.sql import functions as F  # noqa: E402

from common.spark_common import (PG_PASSWORD, PG_URL, PG_USER, _execute, checkpoint, read_topic,  # noqa: E402
                                 spark_session)

GAP = os.getenv("CART_SESSION_GAP", "30 minutes")  # brief: 30 min session window; lower it for a quick demo
spark = spark_session("abandoned-cart")

sessions = (read_topic(spark, "clicks").withWatermark("event_ts", "1 minute")
            .dropDuplicates(["event_id"])
            .groupBy(F.session_window("event_ts", GAP).alias("w"), "session_id", "user_id")
            .agg(F.sum(F.when(F.col("action") == "add_to_cart", 1).otherwise(0)).alias("adds"),
                 F.sum(F.when(F.col("action") == "checkout", 1).otherwise(0)).alias("checkouts")))


def process(df, batch_id):
    abandoned = df.where((F.col("adds") > 0) & (F.col("checkouts") == 0))
    if abandoned.rdd.isEmpty():
        return
    out = abandoned.select(
        F.lit("abandoned_cart").alias("kind"), F.lit("info").alias("severity"),
        F.col("session_id").alias("subject"),
        F.to_json(F.struct("user_id", "adds")).alias("detail"),
        F.col("w.start").alias("window_start"))
    (out.write.format("jdbc").option("url", PG_URL).option("user", PG_USER).option("password", PG_PASSWORD)
        .option("driver", "org.postgresql.Driver").option("dbtable", "analytics._stg_alerts").mode("overwrite").save())
    _execute(spark, "INSERT INTO analytics.alerts (kind, severity, subject, detail, window_start) "
                    "SELECT kind, severity, subject, detail::jsonb, window_start FROM analytics._stg_alerts "
                    "ON CONFLICT (kind, subject, window_start) DO NOTHING")


(sessions.writeStream.outputMode("append").foreachBatch(process)
 .option("checkpointLocation", checkpoint("abandoned_cart")).start().awaitTermination())
