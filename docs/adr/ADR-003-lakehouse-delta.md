# ADR-003 – Lakehouse on MinIO + Delta Lake with four zones

- Status: accepted
- Scope: Volet 2 (data lake & lakehouse)

## Context

BI, marketing and logistics need history and cross-domain analysis (orders × catalog × stock) without loading
the OLTP databases. Raw data must be kept to re-process it when a rule changes, personal data must not reach
analysts, and bad records must not silently pollute reports.

## Decision

- Object storage: **MinIO** (S3 API), one bucket per zone. Table format: **Delta Lake** (ACID writes on files,
  schema enforcement, history and time travel).
- Four zones, each with a promotion rule:

  | Zone | Content | Written by |
  |---|---|---|
  | `raw` | untouched data: Kafka payloads + metadata (streaming), DB snapshots with `batch_id` | `kafka_to_raw.py`, `ingest.py` |
  | `staging` | parsed, typed, de-duplicated; customer e-mail replaced by a salted SHA-256 code | `raw_to_staging.py` |
  | `curated` | rows that passed the quality rules; rejects kept in `_rejects/` with a reason | `staging_to_curated.py` |
  | `consumption` | business aggregates (daily sales, stock levels, warehouse fill, top products) | `curated_to_consumption.py` |

- Quality checks (not null, business rules, duplicate keys) produce a report per run
  (`curated/_quality_reports/`, copied with `make lake-report`).
- Batch reads PostgreSQL as `lake_ro` and MongoDB as `lake_ro` (read-only users).

## Consequences

- Any zone can be rebuilt from the previous one; a wrong transformation is fixed by re-running it, and a bad
  write is undone with Delta time travel (`make time-travel`).
- PII stays in `raw` (restricted bucket) and never reaches `staging` and beyond.
- Spark jobs are batch for now (`make lake-batch`); only the raw landing is streaming.

## Alternatives considered

- *Plain Parquet files*: no atomic overwrite, no history; a failed job leaves half-written tables.
- *A data warehouse (PostgreSQL analytics schema)*: simpler, but does not keep raw events at scale and mixes
  analytical load with OLTP.
