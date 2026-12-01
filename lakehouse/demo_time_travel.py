"""Delta Lake time travel demo: modify a curated table, show history, read an older version, restore it."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from delta.tables import DeltaTable  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from common import ZONES, spark_session  # noqa: E402

spark = spark_session("delta-time-travel")
path = f"{ZONES['curated']}/inventory_stock"
t = DeltaTable.forPath(spark, path)

print("== before:", spark.read.format("delta").load(path).agg(F.sum("quantity")).first()[0], "units")
t.update(set={"quantity": F.col("quantity") + 1000})                 # a bad write
print("== after bad update:", spark.read.format("delta").load(path).agg(F.sum("quantity")).first()[0])
t.history().select("version", "timestamp", "operation").show(truncate=False)
v = t.history().agg(F.max("version")).first()[0]
print("== version", v - 1, "(time travel):",
      spark.read.format("delta").option("versionAsOf", v - 1).load(path).agg(F.sum("quantity")).first()[0])
t.restoreToVersion(v - 1)
print("== restored:", spark.read.format("delta").load(path).agg(F.sum("quantity")).first()[0])
