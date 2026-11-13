#!/bin/bash
# Runs the whole lakehouse batch chain: ingest -> raw_to_staging -> staging_to_curated -> curated_to_consumption
set -euo pipefail
PKG="io.delta:delta-spark_2.12:3.2.0,org.apache.hadoop:hadoop-aws:3.3.4,org.postgresql:postgresql:42.7.3"
SUBMIT="/opt/spark/bin/spark-submit --master local[2] --driver-memory 1g --conf spark.jars.ivy=/tmp/ivy --packages $PKG"
for job in ingestion/batch/ingest.py spark_jobs/raw_to_staging.py spark_jobs/staging_to_curated.py spark_jobs/curated_to_consumption.py "$@"; do
  echo "=== $job"
  (cd /app && $SUBMIT $job)
done
