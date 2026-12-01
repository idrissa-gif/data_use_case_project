# API guide

Single entry point: the Kong gateway, `http://localhost:8000`. Contracts: see [`contracts/README.md`](../../contracts/README.md).
Interactive docs (Swagger UI) through the gateway: `/v1/auth/docs`, `/v1/orders/docs`, `/v1/inventory/docs`,
`/v1/payments/docs`. Catalog: GraphQL SDL in `services/catalog/contracts/schema.graphql`.

## 1. Log in

```bash
TOKEN=$(curl -s -X POST localhost:8000/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<DEMO_USERS_PASSWORD>"}' | jq -r .access_token)
```

## 2. Browse the catalog (GraphQL)

```bash
curl -s localhost:8000/v1/graphql -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"{ products(category: \"kitchen\", limit: 5) { total items { productId name priceCents attributes } } }"}'
```

## 3. Place an order (Saga)

```bash
curl -s -X POST localhost:8000/v1/orders -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $(uuidgen)" \
  -d '{"customer_id": 12347, "items": [{"product_id": "P002", "quantity": 2}]}'
```

| Result | HTTP | Body |
|---|---|---|
| stock reserved, payment ok, stock committed | 201 | `status: "paid"` |
| payment refused (> 200 €) – stock released | 201 | `status: "payment_failed"` |
| same `Idempotency-Key` again | 200 | the same order, nothing redone |
| not enough stock – order cancelled | 409 | `error.code: "insufficient_stock"`, `details.items` |
| unknown product / customer | 422 | `unknown_product` / `unknown_customer` |
| a downstream service is down (circuit open) | 503 | `inventory_unavailable`, `payments_unavailable`… |

The price always comes from the catalog; amounts sent by the client are ignored.

## 4. Dashboard data

| Endpoint | Content |
|---|---|
| `GET /v1/orders/stats?hours=24&window_minutes=60` | counts by status, recent revenue, per-minute windows from Spark |
| `GET /v1/alerts?kind=stock_out_risk&since_minutes=60` | alerts written by the streaming jobs |
| `GET /v1/alerts/summary` | alert counts per kind |
| `GET /v1/inventory-projections` | minutes before stock-out per product and warehouse, most urgent first |
| `GET /v1/warehouses` | fill rate per warehouse (`saturation` above 90 %) |
| `GET /v1/inventory?low_only=true` | lines at or below their reorder level |

## Errors

Same shape everywhere:

```json
{"error": {"code": "insufficient_stock", "message": "insufficient stock",
           "details": {"items": [{"product_id": "P002", "requested": 5000, "available": 1360}]},
           "request_id": "6948fbda-77d4-4e6d-a165-4993de1b1988"}}
```

`request_id` is the `X-Request-ID` set by the gateway, also found in the service logs and the traces (Jaeger).

## Limits

- 600 requests / minute / IP on the gateway, 20 / minute on `/v1/auth/login` → `429`.
- Request body ≤ 1 MB.
- Pagination: `limit` / `offset` (max 500–1000 depending on the endpoint); GraphQL `limit` ≤ 200, depth ≤ 6, ≤ 10 aliases.
