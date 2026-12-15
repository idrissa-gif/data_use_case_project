"""Shape of a document in catalog.products (validated by the $jsonSchema in db/mongo/init/init.js)."""
import re

CATEGORIES = ("home", "kitchen", "stationery", "toys", "garden", "gifts")
PRODUCT_ID = re.compile(r"^P[0-9]{3}$")
# attributes differ per category (color, capacity_ml, min_age_years...): this is why the catalog is a document store.
FIELDS = ("product_id", "name", "category", "price_cents", "attributes", "created_at")

IMAGE_TYPES = {b"\xff\xd8\xff": ("jpg", "image/jpeg"), b"\x89PNG": ("png", "image/png")}


def sniff_image(data: bytes) -> tuple[str, str] | None:
    """(extension, content type) from the file's own bytes, never from the client's claim. SVG is refused on
    purpose: served from our origin it could run scripts."""
    for magic, kind in IMAGE_TYPES.items():
        if data.startswith(magic):
            return kind
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None
