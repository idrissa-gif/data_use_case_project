"""Automatic data-quality rules. Returns (valid_df, rejected_df, report)."""
from pyspark.sql import functions as F


def run_checks(df, name, key, not_null, rules):
    """not_null: columns that must be set; rules: {rule_name: sql_expression_that_must_be_true}."""
    total = df.count()
    cond = F.lit(True)
    failed = []
    reason = F.array()
    for c in not_null:
        bad = F.col(c).isNull()
        reason = F.concat(reason, F.when(bad, F.array(F.lit(f"null:{c}"))).otherwise(F.array()))
    for rname, expr in rules.items():
        bad = ~F.coalesce(F.expr(expr), F.lit(False))
        reason = F.concat(reason, F.when(bad, F.array(F.lit(f"rule:{rname}"))).otherwise(F.array()))
    # duplicates on the business key: keep the first, reject the rest
    w = __import__("pyspark.sql.window", fromlist=["Window"]).Window.partitionBy(*key).orderBy(F.col("ingested_at"))
    scored = (df.withColumn("_rn", F.row_number().over(w))
                .withColumn("_reasons", F.when(F.col("_rn") > 1, F.concat(reason, F.array(F.lit("duplicate_key"))))
                                         .otherwise(reason)))
    valid = scored.where(F.size("_reasons") == 0).drop("_rn", "_reasons")
    rejected = scored.where(F.size("_reasons") > 0).withColumn("reject_reason", F.concat_ws(",", "_reasons")).drop("_rn", "_reasons")
    n_valid, n_rej = valid.count(), rejected.count()
    report = {"dataset": name, "total": total, "valid": n_valid, "rejected": n_rej,
              "pass_rate_pct": round(100.0 * n_valid / total, 2) if total else 100.0}
    return valid, rejected, report
