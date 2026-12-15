from datetime import datetime, timezone

from pymongo import ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.exceptions.errors import Conflict

PROJECTION = {"_id": 0}


class ProductRepository:
    def __init__(self, collection: Collection):
        self.col = collection

    def search(self, category, search, min_price, max_price, limit, offset) -> tuple[list[dict], int]:
        f: dict = {}
        if category:
            f["category"] = category
        if search:
            f["$text"] = {"$search": search}
        if min_price is not None or max_price is not None:
            f["price_cents"] = {k: v for k, v in (("$gte", min_price), ("$lte", max_price)) if v is not None}
        cursor = self.col.find(f, PROJECTION).sort("product_id", 1).skip(offset).limit(limit)
        return list(cursor), self.col.count_documents(f)

    def get(self, product_id: str) -> dict | None:
        return self.col.find_one({"product_id": product_id}, PROJECTION)

    def get_many(self, product_ids: list[str]) -> list[dict]:
        return list(self.col.find({"product_id": {"$in": product_ids}}, PROJECTION))

    def categories(self) -> list[str]:
        return sorted(self.col.distinct("category"))

    def insert(self, doc: dict) -> dict:
        doc = {**doc, "created_at": datetime.now(timezone.utc)}
        try:
            self.col.insert_one(dict(doc))
        except DuplicateKeyError as exc:
            raise Conflict("product already exists", code="product_exists") from exc
        return doc

    def update(self, product_id: str, changes: dict) -> dict | None:
        return self.col.find_one_and_update({"product_id": product_id}, {"$set": changes},
                                            projection=PROJECTION, return_document=ReturnDocument.AFTER)

    def unset(self, product_id: str, field: str) -> dict | None:
        return self.col.find_one_and_update({"product_id": product_id}, {"$unset": {field: ""}},
                                            projection=PROJECTION, return_document=ReturnDocument.AFTER)

    def delete(self, product_id: str) -> bool:
        return self.col.delete_one({"product_id": product_id}).deleted_count == 1
