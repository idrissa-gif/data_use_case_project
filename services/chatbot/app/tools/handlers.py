"""One handler per intent. Each returns a small JSON-friendly dict ("facts") used both to build the
deterministic answer and as the only context given to the language model."""
from app.exceptions.errors import NotFound
from app.nlu.router import Intent
from app.tools.clients import Caller, Downstream

PRODUCTS = """query($category: String, $search: String, $min: Int, $max: Int, $limit: Int!) {
  products(category: $category, search: $search, minPrice: $min, maxPrice: $max, limit: $limit) {
    total items { productId name category priceCents attributes imageUrl } } }"""
PRODUCT = "query($id: String!) { product(productId: $id) { productId name category priceCents attributes imageUrl } }"
CATEGORIES = "query { categories }"


def _eur(cents: int) -> str:
    return f"{cents / 100:.2f}".replace(".", ",") + " €"


def _product(p: dict) -> dict:
    return {"id": p["productId"], "name": p["name"], "category": p["category"], "price": _eur(p["priceCents"]),
            "attributes": p.get("attributes") or {}, "image": p.get("imageUrl")}


class Tools:
    def __init__(self, downstream: Downstream):
        self.d = downstream

    def run(self, intent: Intent, caller: Caller) -> dict:
        return getattr(self, "t_" + intent.name)(caller, **intent.params)

    # ── shared (customers and staff) ────────────────────────────────────────────────────────────
    def t_search(self, c: Caller, keywords=(), max_cents=None, min_cents=None) -> dict:
        cats = self.d.graphql(CATEGORIES, {}, c)["categories"]
        category = next((k for k in cats if any(w == k.lower() for w in keywords)), None)
        words = [w for w in keywords if w != (category or "").lower()]
        found: dict[str, dict] = {}
        score: dict[str, int] = {}
        for w in (words or [None])[:3]:  # one query per keyword; products matching several rank first
            page = self.d.graphql(PRODUCTS, {"category": category, "search": w, "min": min_cents,
                                             "max": max_cents, "limit": 8}, c)["products"]
            for p in page["items"]:
                found[p["productId"]] = p
                score[p["productId"]] = score.get(p["productId"], 0) + 1
        ranked = sorted(found.values(), key=lambda p: (-score[p["productId"]], p["priceCents"]))[:5]
        return {"query": list(keywords), "category": category, "count": len(ranked),
                "products": [_product(p) for p in ranked]}

    def t_product(self, c: Caller, product_id: str) -> dict:
        p = self.d.graphql(PRODUCT, {"id": product_id}, c)["product"]
        if not p:
            raise NotFound("product not found")
        return {"product": _product(p)}

    def t_categories(self, c: Caller) -> dict:
        return {"categories": self.d.graphql(CATEGORIES, {}, c)["categories"]}

    # ── customer only ───────────────────────────────────────────────────────────────────────────
    def t_availability(self, c: Caller, product_id: str) -> dict:
        prod = self.t_product(c, product_id)["product"]
        rows = self.d.get("inventory", "/v1/inventory", c, {"product_id": product_id, "limit": 100})
        # Customers only learn whether the item can be ordered, never the quantities or warehouses.
        return {"product": prod, "in_stock": sum(r["available"] for r in rows) > 0}

    def t_order_status(self, c: Caller, order_id: str, customer_id: int | None) -> dict:
        if customer_id is None:
            return {"needs_customer_id": True, "order_id": order_id}
        try:
            o = self.d.get("orders", f"/v1/orders/{order_id}", c)
        except NotFound:
            o = None
        # Same answer for "unknown order" and "not your order": no way to probe other customers' orders.
        if not o or o["customer_id"] != customer_id:
            return {"order_id": order_id, "found": False}
        return {"order_id": order_id, "found": True, "status": o["status"], "total": _eur(o["total_cents"]),
                "date": (o.get("created_at") or "")[:10], "lines": len(o["items"])}

    # ── staff only (the downstream role check is the real gate) ─────────────────────────────────
    def t_stock(self, c: Caller, product_id: str) -> dict:
        prod = self.t_product(c, product_id)["product"]
        rows = self.d.get("inventory", "/v1/inventory", c, {"product_id": product_id, "limit": 100})
        return {"product": prod, "total_available": sum(r["available"] for r in rows),
                "warehouses": [{"warehouse_id": r["warehouse_id"], "available": r["available"],
                                "reorder_level": r["reorder_level"]} for r in rows]}

    def t_low_stock(self, c: Caller) -> dict:
        rows = self.d.get("inventory", "/v1/inventory", c, {"low_only": "true", "limit": 10})
        return {"count_shown": len(rows), "lines": [{"product_id": r["product_id"], "warehouse_id": r["warehouse_id"],
                                                     "available": r["available"], "reorder_level": r["reorder_level"]}
                                                    for r in rows]}

    def t_alerts(self, c: Caller) -> dict:
        summary = self.d.get("inventory", "/v1/alerts/summary", c, {"since_minutes": 1440})
        recent = self.d.get("inventory", "/v1/alerts", c, {"since_minutes": 1440, "limit": 5})
        return {"since_hours": 24, "counts": summary["counts"],
                "latest": [{"kind": a["kind"], "severity": a["severity"], "subject": a["subject"]} for a in recent]}

    def t_warehouses(self, c: Caller) -> dict:
        rows = self.d.get("inventory", "/v1/warehouses", c)
        return {"warehouses": [{"name": w["name"], "city": w["city"], "fill_rate_pct": float(w["fill_rate_pct"]),
                                "status": w["status"]} for w in rows]}

    def t_projections(self, c: Caller) -> dict:
        rows = self.d.get("inventory", "/v1/inventory-projections", c, {"limit": 5})
        return {"most_urgent": [{"product_id": r["product_id"], "warehouse_id": r["warehouse_id"],
                                 "stock_left": r["stock_left"], "minutes_to_zero": r["minutes_to_zero"]} for r in rows]}

    def t_orders_stats(self, c: Caller) -> dict:
        s = self.d.get("orders", "/v1/orders/stats", c, {"hours": 24})
        return {"hours": s["hours"], "orders": s["orders_recent"], "revenue": _eur(s["revenue_recent_cents"]),
                "by_status": s["by_status"]}

    def t_order_lookup(self, c: Caller, order_id: str) -> dict:
        o = self.d.get("orders", f"/v1/orders/{order_id}", c)
        return {"order_id": o["id"], "customer_id": o["customer_id"], "status": o["status"],
                "total": _eur(o["total_cents"]), "date": (o.get("created_at") or "")[:16],
                "items": [{"product_id": i["product_id"], "quantity": i["quantity"]} for i in o["items"]]}

    # ── no data needed ──────────────────────────────────────────────────────────────────────────
    def t_help(self, c: Caller) -> dict:
        return {}

    def t_greeting(self, c: Caller) -> dict:
        return {}

    def t_staff_only(self, c: Caller) -> dict:
        return {}
