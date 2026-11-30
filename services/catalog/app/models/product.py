"""Shape of a document in catalog.products (validated by the $jsonSchema in db/mongo/init/init.js)."""
import re

CATEGORIES = ("home", "kitchen", "stationery", "toys", "garden", "gifts")
PRODUCT_ID = re.compile(r"^P[0-9]{3}$")
# attributes differ per category (color, capacity_ml, min_age_years...): this is why the catalog is a document store.
FIELDS = ("product_id", "name", "category", "price_cents", "attributes", "created_at")
