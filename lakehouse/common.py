"""Shared Spark/Delta/MinIO configuration for the lakehouse jobs."""
import os

from pyspark.sql import SparkSession

MINIO = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
ZONES = {z: f"s3a://{z}" for z in ("raw", "staging", "curated", "consumption")}
PG_URL = f"jdbc:postgresql://{os.getenv('POSTGRES_HOST', 'postgres')}:5432/{os.getenv('POSTGRES_DB', 'market')}"
PG_USER = os.getenv("LAKE_DB_USER", "lake_ro")
PG_PASSWORD = os.getenv("LAKE_DB_PASSWORD", os.getenv("ORDERS_DB_PASSWORD", ""))
PII_SALT = os.getenv("PII_SALT", os.getenv("JWT_SECRET", "dev-salt"))


def spark_session(name):
    return (SparkSession.builder.appName(name)
            .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
            .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
            .config("spark.hadoop.fs.s3a.endpoint", MINIO)
            .config("spark.hadoop.fs.s3a.access.key", os.environ["MINIO_ROOT_USER"])
            .config("spark.hadoop.fs.s3a.secret.key", os.environ["MINIO_ROOT_PASSWORD"])
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
            .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
            .config("spark.sql.shuffle.partitions", "4")
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate())


def pg_read(spark, table):
    return (spark.read.format("jdbc").option("url", PG_URL).option("dbtable", table)
            .option("user", PG_USER).option("password", PG_PASSWORD)
            .option("driver", "org.postgresql.Driver").load())
