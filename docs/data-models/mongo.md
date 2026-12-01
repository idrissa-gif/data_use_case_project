# MongoDB data model – catalog

Database `catalog`, collection `products` (`db/mongo/init/init.js`, seeded from `data/sample/products.json`).

```json
{
  "product_id": "P003",
  "name": "White Hanging Heart T-Light Holder",
  "category": "home",
  "price_cents": 295,
  "attributes": { "color": "white", "material": "metal" },
  "created_at": "2026-11-30T08:55:20Z"
}
```

| Field | Type | Rule |
|---|---|---|
| `product_id` | string | required, `^P[0-9]{3}$`, unique index – the link with `inventory.stock.product_id` |
| `name` | string | required, text index (search) |
| `category` | string | required, one of `home, kitchen, stationery, toys, garden, gifts` |
| `price_cents` | int/long | required, ≥ 0 |
| `attributes` | object | free: depends on the category (`color`, `capacity_ml`, `material`, `min_age_years`, `gift_wrap`…) |
| `created_at` | date | set on insert |

Validation is done twice: by the `$jsonSchema` validator of the collection, and by the catalog service before
writing (so the API returns a clear error code such as `invalid_category`).

## Indexes

| Index | Used by |
|---|---|
| `{product_id: 1}` unique | `product`, `productsByIds` (pricing an order) |
| `{category: 1, price_cents: 1}` | catalog page filtered by category and price range |
| `{name: "text"}` | search box |

## Users

| User | Roles | Used by |
|---|---|---|
| `catalog_svc` | `readWrite` on `catalog` | catalog service |
| `lake_ro` | `read` on `catalog` | lakehouse batch ingestion |
| root | – | init scripts only |

## Why a document store

The attributes differ for every category and new product types appear without notice; a document model avoids
a migration per new attribute and keeps a product in one read. See ADR-002.
