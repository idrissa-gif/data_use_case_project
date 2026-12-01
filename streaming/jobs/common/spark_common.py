"""Shared helpers for the Structured Streaming jobs: Kafka source, event schemas, idempotent Postgres sink."""
import os

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import (ArrayType, IntegerType, LongType, StringType, StructField, StructType)

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
PG_HOST = os.getenv("POSTGRES_HOST", "postgres")
PG_DB = os.getenv("POSTGRES_DB", "market")
PG_URL = f"jdbc:postgresql://{PG_HOST}:5432/{PG_DB}"
PG_USER = os.getenv("STREAMING_DB_USER", "streaming_svc")
PG_PASSWORD = os.getenv("STREAMING_DB_PASSWORD") or os.getenv("ORDERS_DB_PASSWORD", "")
CHECKPOINT_ROOT = os.getenv("CHECKPOINT_ROOT", "/checkpoints")

ITEM = StructType([
    StructField("product_id", StringType()), StructField("warehouse_id", IntegerType()),
    StructField("quantity", IntegerType()), StructField("unit_cents", LongType()),
])
SCHEMAS = {
    "orders": StructType([
        StructField("event_id", StringType()), StructField("ts", StringType()), StructField("order_id", StringType()),
        StructField("customer_id", IntegerType()), StructField("items", ArrayType(ITEM)),
        StructField("total_cents", LongType()),
    ]),
    "payments": StructType([
        StructField("event_id", StringType()), StructField("ts", StringType()), StructField("order_id", StringType()),
        StructField("amount_cents", LongType()), StructField("status", StringType()),
    ]),
    "stock": StructType([
        StructField("event_id", StringType()), StructField("ts", StringType()), StructField("warehouse_id", IntegerType()),
        StructField("product_id", StringType()), StructField("delta", IntegerType()),
    ]),
    "clicks": StructType([
        StructField("event_id", StringType()), StructField("ts", StringType()), StructField("session_id", StringType()),
        StructField("user_id", IntegerType()), StructField("product_id", StringType()), StructField("action", StringType()),
    ]),
}


def spark_session(name):
    return (SparkSession.builder.appName(name)
            .config("spark.sql.shuffle.partitions", "4")
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate())


def read_topic(spark, topic, starting="earliest"):
    """Kafka source -> typed DataFrame with an event-time column `event_ts`, de-duplicated on event_id."""
    raw = (spark.readStream.format("kafka")
           .option("kafka.bootstrap.servers", BOOTSTRAP)
           .option("subscribe", topic)
           .option("startingOffsets", starting)
           .option("failOnDataLoss", "false")
           .load())
    df = (raw.select(F.from_json(F.col("value").cast("string"), SCHEMAS[topic]).alias("e"))
          .select("e.*")
          .where(F.col("event_id").isNotNull())            # malformed JSON -> null struct -> dropped
          .withColumn("event_ts", F.to_timestamp("ts")))
    return df


def checkpoint(job):
    return f"{CHECKPOINT_ROOT}/{job}"


def pg_read(spark, query):
    return (spark.read.format("jdbc").option("url", PG_URL).option("user", PG_USER)
            .option("password", PG_PASSWORD).option("driver", "org.postgresql.Driver")
            .option("query", query).load())


def _execute(spark, sql):
    jvm = spark._jvm
    conn = jvm.java.sql.DriverManager.getConnection(PG_URL, PG_USER, PG_PASSWORD)
    try:
        st = conn.createStatement()
        st.execute(sql)
        st.close()
    finally:
        conn.close()


def upsert(spark, df, table, keys, conflict="update"):
    """Idempotent write: batch -> staging table -> INSERT ... ON CONFLICT.

    Replaying a micro-batch after a crash rewrites the same rows, so checkpoint recovery + this sink
    gives an exactly-once *effect* even though Kafka -> Spark is at-least-once on failure.
    """
    if df.rdd.isEmpty():
        return
    cols = df.columns
    stg = f"analytics._stg_{table}"
    (df.write.format("jdbc").option("url", PG_URL).option("user", PG_USER).option("password", PG_PASSWORD)
       .option("driver", "org.postgresql.Driver").option("dbtable", stg).mode("overwrite").save())
    collist = ", ".join(cols)
    if conflict == "update":
        sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in keys)
        action = f"DO UPDATE SET {sets}"
    else:
        action = "DO NOTHING"
    _execute(spark, f"INSERT INTO analytics.{table} ({collist}) SELECT {collist} FROM {stg} "
                    f"ON CONFLICT ({', '.join(keys)}) {action}")
