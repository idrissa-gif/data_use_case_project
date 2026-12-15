# RBAC matrix

Authentication: `POST /v1/auth/login` returns a JWT (HS256, 15 min, claims `sub`, `role`, `iss=market-auth`, `exp`).

Two checks on every call:

1. **Gateway (Kong `jwt` plugin)** – no token, bad signature or expired token → **401**. Only `/v1/auth/login`,
   `/v1/health/*` and the API docs are public. Login is limited to 20 attempts / minute / IP.
2. **Service** – verifies the token again (a call that bypasses the gateway on the internal network is refused too)
   and checks the role required by the endpoint → **403**.

`admin` is allowed everywhere. The auth service re-reads the user on its own endpoints, so a disabled or demoted
account loses access to them at once; elsewhere the 15-minute token lifetime bounds that window.

| Endpoint | admin | catalog_manager | analyst | logistics | service_account |
|---|:-:|:-:|:-:|:-:|:-:|
| `POST /v1/auth/login` (public) | ✓ | ✓ | ✓ | ✓ | ✓ |
| `GET /v1/auth/me` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `GET/POST/PATCH /v1/admin/users` | ✓ | | | | |
| GraphQL queries (`products`, `product`, `productsByIds`, `categories`) | ✓ | ✓ | ✓ | ✓ | ✓ |
| GraphQL mutations (`createProduct`, `updateProduct`, `deleteProduct`) | ✓ | ✓ | | | |
| `POST /v1/orders` (place an order) | ✓ | | | | ✓ |
| `GET /v1/orders`, `GET /v1/orders/{id}` | ✓ | | ✓ | ✓ | ✓ |
| `GET /v1/orders/stats` | ✓ | | ✓ | ✓ | |
| `GET /v1/customers` (no e-mail returned) | ✓ | | ✓ | | ✓ |
| `POST/DELETE /v1/products/{id}/image` (product picture) | ✓ | ✓ | | | |
| `GET /media/<file>` (pictures, through the frontend, public) | public | | | | |
| `POST /v1/auth/register` (public, rate limited): creates a `customer`, never another role | public | | | | |
| `GET /v1/shop/products`, `GET /v1/shop/categories` (public storefront, read-only, no stock) | public | | | | |
| `POST /v1/shop/orders`, `GET /v1/shop/orders` (a customer orders for, and sees only, themselves) | ✓ | | | | |
| `GET /v1/inventory` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `PATCH /v1/inventory/{product}/{warehouse}` (delivery / correction) | ✓ | | | ✓ | |
| `POST /v1/inventory/reservations[/{order}/release\|commit]` (Saga) | ✓ | | | | ✓ |
| `GET /v1/warehouses`, `/v1/alerts`, `/v1/alerts/summary`, `/v1/inventory-projections` | ✓ | ✓ | ✓ | ✓ | |
| `POST /v1/chat` (staff assistant: answers only with data the caller's own role can read) | ✓ | ✓ | ✓ | ✓ | ✓ |
| `POST /v1/chat/shop` (public customer assistant, 20 req/min/IP, read-only, no stock quantities, no personal data) | public | | | | |
| `POST /v1/payments` (charge) | ✓ | | | | ✓ |
| `GET /v1/payments`, `GET /v1/payments/{id}` | ✓ | | ✓ | | ✓ |

## Roles

| Role | Who | Why these rights |
|---|---|---|
| `admin` | platform owner | everything, user management |
| `catalog_manager` | merchandising team | edits products and prices, reads stock and alerts to decide |
| `analyst` | BI / marketing | reads orders, payments and dashboards, changes nothing |
| `logistics` | warehouse team | stock movements, fill rates, stock-out alerts |
| `service_account` | the orders service | only the Saga calls (reserve / release / commit, charge) and catalog reads |
| `customer` | a shopper who signed up on the storefront | `/v1/shop/orders` only. The customer id comes from the token (`cid` claim), never from the request, so a customer cannot order for or read someone else. Every staff API answers 403 |

## Data-level rules

- Database roles mirror the services: `orders_svc`, `inventory_svc`, `payments_svc`, `auth_svc` only see their own
  schema; `streaming_svc` writes `analytics` and reads stock; `lake_ro` is read-only. MongoDB: `catalog_svc`
  (readWrite on `catalog`), `lake_ro` (read).
- Customer e-mails stay in `orders.customers`; the API never returns them and the lakehouse replaces them with a
  salted hash from the staging zone on.
- Secrets live only in `.env` (git-ignored). Each container receives only its own credentials.
