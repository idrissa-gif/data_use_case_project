"""Catalog business rules: validation of product documents before they reach MongoDB."""
from prometheus_client import Counter

from app.exceptions.errors import BadRequest, NotFound
import hashlib

from app.core.config import get_settings
from app.models.product import CATEGORIES, PRODUCT_ID, sniff_image

CHANGES = Counter("catalog_changes_total", "Catalog writes", ["operation"])


class CatalogService:
    def __init__(self, repo, images=None):
        self.repo = repo
        self.images = images

    @staticmethod
    def _validate(category=None, price_cents=None, product_id=None, name=None):
        if product_id is not None and not PRODUCT_ID.match(product_id):
            raise BadRequest("product_id must look like P001", code="invalid_product_id")
        if category is not None and category not in CATEGORIES:
            raise BadRequest(f"category must be one of {', '.join(CATEGORIES)}", code="invalid_category")
        if price_cents is not None and price_cents < 0:
            raise BadRequest("price_cents must be >= 0", code="invalid_price")
        if name is not None and not name.strip():
            raise BadRequest("name must not be empty", code="invalid_name")

    def search(self, category=None, search=None, min_price=None, max_price=None, limit=50, offset=0):
        if not 1 <= limit <= 200 or offset < 0:
            raise BadRequest("limit must be 1..200 and offset >= 0")
        return self.repo.search(category, search, min_price, max_price, limit, offset)

    def get(self, product_id: str) -> dict | None:
        return self.repo.get(product_id)

    def get_many(self, product_ids: list[str]) -> list[dict]:
        if len(product_ids) > 500:
            raise BadRequest("at most 500 ids")
        return self.repo.get_many(product_ids)

    def create(self, product_id, name, category, price_cents, attributes) -> dict:
        self._validate(category, price_cents, product_id, name)
        doc = self.repo.insert({"product_id": product_id, "name": name.strip(), "category": category,
                                "price_cents": price_cents, "attributes": attributes or {}})
        CHANGES.labels("create").inc()
        return doc

    def update(self, product_id, changes: dict) -> dict:
        changes = {k: v for k, v in changes.items() if v is not None}
        if not changes:
            raise BadRequest("nothing to update")
        self._validate(changes.get("category"), changes.get("price_cents"), name=changes.get("name"))
        doc = self.repo.update(product_id, changes)
        if not doc:
            raise NotFound("product not found")
        CHANGES.labels("update").inc()
        return doc

    def delete(self, product_id) -> bool:
        if not self.repo.delete(product_id):
            raise NotFound("product not found")
        CHANGES.labels("delete").inc()
        return True

    def set_image(self, product_id: str, data: bytes) -> dict:
        if not data:
            raise BadRequest("empty file", code="empty_image")
        if len(data) > get_settings().image_max_bytes:
            raise BadRequest(f"image larger than {get_settings().image_max_bytes // 1000} KB", code="image_too_large")
        kind = sniff_image(data)
        if kind is None:
            raise BadRequest("only JPEG, PNG and WebP images are accepted", code="invalid_image")
        product = self.repo.get(product_id)
        if not product:
            raise NotFound("product not found")
        old_key = product.get("image_key")
        ext, content_type = kind
        # The content hash is part of the name: a new picture gets a new URL, so no browser or proxy cache goes stale.
        key = f"{product_id}-{hashlib.sha256(data).hexdigest()[:10]}.{ext}"
        self.images.put(key, data, content_type)
        doc = self.repo.update(product_id, {"image_key": key})
        if old_key and old_key != key:
            self.images.delete(old_key)
        CHANGES.labels("image").inc()
        return doc

    def remove_image(self, product_id: str) -> dict:
        product = self.repo.get(product_id)
        if not product:
            raise NotFound("product not found")
        if product.get("image_key"):
            self.images.delete(product["image_key"])
            product = self.repo.unset(product_id, "image_key")
        return product
