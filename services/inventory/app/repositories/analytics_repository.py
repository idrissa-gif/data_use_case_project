"""Read-only access to the results of the streaming jobs (schema `analytics`, granted SELECT) and the fill view."""
from sqlalchemy import text
from sqlalchemy.orm import Session


class AnalyticsRepository:
    def __init__(self, db: Session):
        self.db = db

    def alerts(self, kind: str | None, since_minutes: int, limit: int) -> list[dict]:
        sql = ("SELECT id, kind, severity, subject, detail, window_start, created_at FROM analytics.alerts "
               "WHERE created_at >= now() - make_interval(mins => :since) "
               + ("AND kind = :kind " if kind else "") + "ORDER BY created_at DESC, id DESC LIMIT :limit")
        return [dict(r) for r in self.db.execute(text(sql), {"since": since_minutes, "kind": kind, "limit": limit}).mappings()]

    def alert_counts(self, since_minutes: int) -> dict[str, int]:
        rows = self.db.execute(text("SELECT kind, count(*) AS n FROM analytics.alerts "
                                    "WHERE created_at >= now() - make_interval(mins => :since) GROUP BY kind"),
                               {"since": since_minutes}).mappings()
        return {r["kind"]: r["n"] for r in rows}

    def projections(self, limit: int) -> list[dict]:
        # Latest window per (product, warehouse), most urgent first.
        sql = """
            SELECT DISTINCT ON (product_id, warehouse_id) product_id, warehouse_id, window_start,
                   sales_per_min, stock_left, minutes_to_zero
            FROM analytics.stock_projection
            ORDER BY product_id, warehouse_id, window_start DESC"""
        rows = [dict(r) for r in self.db.execute(text(sql)).mappings()]
        rows.sort(key=lambda r: (r["minutes_to_zero"] is None, r["minutes_to_zero"] or 0))
        return rows[:limit]

    def warehouse_fill(self) -> list[dict]:
        sql = ("SELECT f.warehouse_id, f.name, w.city, f.capacity_units, f.units_stored, f.fill_rate_pct, f.status "
               "FROM inventory.warehouse_fill f JOIN inventory.warehouses w ON w.id = f.warehouse_id ORDER BY f.warehouse_id")
        return [dict(r) for r in self.db.execute(text(sql)).mappings()]
