"""Streaming ingestion: Kafka -> raw zone (Delta, append-only, untouched payload + Kafka metadata)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from pyspark.sql import functions as F  # noqa: E402

from common import ZONES, spark_session  # noqa: E402

TOPICS = ["orders", "payments", "stock", "deliveries", "clicks"]
spark = spark_session("kafka-to-raw")

for topic in TOPICS:
    (spark.readStream.format("kafka")
     .option("kafka.bootstrap.servers", os.getenv("KAFKA_BOOTSTRAP", "kafka:9092"))
     .option("subscribe", topic).option("startingOffsets", "earliest").option("failOnDataLoss", "false").load()
     .select(F.col("value").cast("string").alias("payload"), "topic", "partition", "offset",
             F.col("timestamp").alias("kafka_ts"), F.current_timestamp().alias("ingested_at"),
             F.to_date(F.current_timestamp()).alias("ingest_date"))
     .writeStream.format("delta").outputMode("append").partitionBy("ingest_date")
     .option("checkpointLocation", f"/checkpoints/raw_{topic}")
     .start(f"{ZONES['raw']}/stream/{topic}"))

spark.streams.awaitAnyTermination()
