# Market – Smart Inventory Management

End-to-end data platform for **Market**, a fictional e-commerce retailer. Goal: **prevent products from running out of stock** by combining transactional data, real-time streaming and a lakehouse, exposed through documented APIs.

## Architecture

![Target architecture](docs/architecture/architecture.png)

Five stacked layers: sources → ingestion/streaming → storage → services & APIs → consumers.

```mermaid
flowchart TB
    subgraph SRC["1. Sources"]
        S1[Clicks / searches]
        S2[Orders]
        S3[Payments]
        S4[Stock & deliveries]
    end

    subgraph ING["2. Ingestion & streaming (Volet 4)"]
        K[(Kafka<br/>topics: clicks, orders,<br/>payments, stock, deliveries)]
        SP[Spark Structured Streaming<br/>windows · watermark · checkpoints]
        AL[Alerts: stock-out risk,<br/>payment failure, order spike,<br/>abandoned cart]
    end

    subgraph STO["3. Storage"]
        subgraph OLTP["OLTP (Volet 1)"]
            PG[(PostgreSQL<br/>schemas: orders · inventory<br/>payments · auth)]
            MG[(MongoDB<br/>catalog)]
        end
        subgraph LH["Lakehouse (Volet 2) – MinIO + Delta Lake"]
            RAW[raw] --> STG[staging<br/>PII pseudonymised] --> CUR[curated<br/>quality checked] --> CON[consumption]
        end
    end

    subgraph SVC["4. Services & APIs (Volet 3)"]
        GW{{API Gateway – Kong<br/>JWT · rate limit · /v1}}
        AUTH[auth<br/>JWT + RBAC]
        ORD[orders<br/>REST · Saga]
        INV[inventory<br/>REST · reserve/release]
        PAY[payments<br/>REST]
        CAT[catalog<br/>GraphQL]
    end

    subgraph CNS["5. Consumers"]
        UI[Frontend – 5 tabs<br/>Overview · Orders · Catalog<br/>Logistics · Observability]
        BI[BI / marketing / logistics teams]
    end

    subgraph OBS["Observability"]
        OT[OpenTelemetry] --> PR[Prometheus] --> GF[Grafana]
    end

    S1 & S2 & S3 & S4 --> K
    K --> SP --> AL
    SP --> PG
    K --> RAW
    CUR -.Spark batch.-> CON
    PG -.batch ingest.-> RAW
    MG -.batch ingest.-> RAW

    UI --> GW
    BI --> GW
    GW --> AUTH & ORD & INV & PAY & CAT
    ORD --> INV & PAY & CAT
    AUTH & ORD & INV & PAY --> PG
    CAT --> MG
    ORD & INV & PAY -- events --> K
    AL --> GW
    CON --> GW

    SVC -. metrics, traces, logs .-> OT
    K -. lag .-> PR
```

### Layers

| Layer | Components | Role |
|---|---|---|
| Sources | Event generator, services | Clicks, orders, payments, stock and delivery events |
| Ingestion & streaming | Kafka (KRaft), Spark Structured Streaming | Windowed aggregates, stock-out alerts, abandoned carts; checkpointed, exactly-once |
| Storage | PostgreSQL, MongoDB, MinIO + Delta Lake | OLTP (strong consistency) · flexible catalog · analytical lakehouse |
| Services & APIs | Kong, auth, orders, inventory, payments, catalog, chatbot | Microservices, each owning its data; REST + GraphQL, contract-first, versioned |
| Consumers | React frontend, BI teams | Live dashboard and API access, controlled by RBAC |

### Microservices

| Service | API | Data | Calls |
|---|---|---|---|
| orders | REST `/v1/orders`, `/v1/customers`, `/v1/orders/stats` | PostgreSQL schema `orders` | catalog, inventory, payments |
| inventory | REST `/v1/inventory`, `/v1/warehouses`, `/v1/alerts`, `/v1/inventory-projections` | PostgreSQL schemas `inventory` (+ read `analytics`) | – |
| payments | REST `/v1/payments` (refuses > 200 €) | PostgreSQL schema `payments` | – |
| catalog | GraphQL `/v1/graphql`, REST `/v1/products/{id}/image` (pictures) | MongoDB `catalog` + remote image store | – |
| auth | REST `/v1/auth`, `/v1/admin` | PostgreSQL schema `auth` | – |
| chatbot | REST `/v1/chat` (staff, JWT), `/v1/chat/shop` (customers, public) | none (read-only, Hugging Face model) | catalog, orders, inventory |

Rules: one PostgreSQL role per schema, no cross-service table access, no cross-service foreign keys (`product_id`/`order_id` are checked in code), prices in cents.

### Chatbot

`chatbot` answers in French for two audiences: staff (`/v1/chat`, uses the caller's own JWT so RBAC applies) and
customers (`/v1/chat/shop`, public, read-only). Rules pick the intent and call the existing APIs; a Hugging Face
model (`Qwen/Qwen2.5-0.5B-Instruct`, CPU) phrases the answer from the returned facts, with a template fallback if it
is not loaded, too slow, or states a number that is not in the data. First start downloads the model (~1 GB) into the
`hf_models` volume; `CHAT_LLM_ENABLED=false` disables it. To use another machine's GPU through Ollama set `CHAT_BACKEND=ollama`, `OLLAMA_URL` and `OLLAMA_MODEL` in `.env` (private network only). With a local NVIDIA GPU (4 GB is enough for the 1.5B model), add the override: `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build chatbot`. UI tab "Assistant". See ADR-005.

### Storefront (`/#shop`)

The public shop lists the catalogue without any account (`GET /v1/shop/products`, read-only, no stock figures). A
shopper fills a cart, and signs in or signs up (`POST /v1/auth/register`, role `customer`) only when they order
(`POST /v1/shop/orders`, same Saga as staff orders). The customer id is read from the token, so a customer can only
order for and list their own orders, and every staff API answers 403 to a customer token. The assistant sits on the
side and can be hidden. Accounts created before this feature need the one-off migration in
`db/postgres/migrations/001_customer_accounts.sql`.

### Product pictures

Pictures are stored on another machine (a teammate's PC) in a small nginx file store reached through an SSH tunnel.
Only the file name is kept in the product document; the UI loads `/media/<file>` through its own nginx. Catalog
managers add or change a picture from the **Catalogue** tab, or in bulk with `scripts/seed_product_images.py`
(placeholders, or real photos named `P012.jpg` with `--dir`).

1. On the storage PC: `./scripts/image-store/setup-image-store.sh` (needs Docker; prints a user and password).
2. On the platform PC: put them in `.env` (`IMAGES_STORE_USER`, `IMAGES_STORE_PASSWORD`), start the tunnel
   (`ssh -N market-gpu`, which forwards `localhost:9000`) and restart `catalog` and `frontend`.
3. Upload: `DEMO_USERS_PASSWORD=… python scripts/seed_product_images.py`.

Real photos: every product in `scripts/catalog.csv` is a real listing from the Amazon Berkeley Objects dataset
(published by Amazon under CC BY 4.0), so each product has its own catalog photo. On the storage PC,
`python3 scripts/image-store/fetch_product_photos.py --out ~/product-photos` downloads them (800 px with Pillow
installed; the attribution is kept in `credits.csv`). Check `review.html`, then copy the folder to the platform PC and run
`seed_product_images.py --dir <folder> --replace`.

See ADR-006.

### Order flow (Saga)

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant O as Orders
    participant I as Inventory
    participant P as Payments
    C->>G: POST /v1/orders (JWT, idempotency key)
    G->>O: verified request
    O->>I: reserve stock
    I-->>O: reserved
    O->>P: charge
    alt payment OK
        P-->>O: paid
        O-->>C: 201 paid
    else payment failed
        P-->>O: failed
        O->>I: release stock (compensation)
        O-->>C: 201 payment_failed
    end
    Note over O,I: insufficient stock -> 409, order cancelled<br/>service down -> 503, stock released
```

### Data lake zones

| Zone | Content | Promoted when |
|---|---|---|
| raw | Untouched Kafka / batch data | On arrival |
| staging | Cleaned, email replaced by a code | Schema valid |
| curated | Quality-checked Delta tables (rejects set aside) | No nulls, no duplicates, sane values |
| consumption | Aggregates ready for BI and APIs | Business rules applied |

### Stock-out prevention pipeline

1. Inventory and order events are published to Kafka (partitioned by `warehouse_id`).
2. Spark computes sliding one-minute windows of sales velocity vs. remaining stock.
3. When projected stock falls below the threshold, an alert is written and shown on the Overview tab.
4. Warehouse fill rate above 90 % raises a saturation alert on the Logistics tab.

### Security (RBAC)

Gateway validates the JWT (401 otherwise); each service checks the role (403 otherwise). Roles: `admin`, `catalog_manager`, `analyst`, `logistics`, `service_account`. See `docs/rbac-matrix.md`.

## Repository layout

```
contracts/       Kafka event contracts (JSON Schema) + index of all API contracts
services/        orders, inventory, payments, catalog, auth, chatbot – one folder, one FastAPI app, one schema each
                 (routers / schemas / services / clients / repositories / models / security / core / exceptions,
                  contracts/ and tests/ inside every service)
gateway/kong/    API gateway config (template + start script that injects the JWT secret)
frontend/        React 5-tab dashboard served by nginx, talks only to the gateway
db/              PostgreSQL + MongoDB init, schemas, seeds, EXPLAIN demo, backup/restore test
data/sample/     sample of the UCI Online Retail II dataset used by the seeds and the event generator
kafka/           topic creation
streaming/       event generator + Spark Structured Streaming jobs (+ contract test)
lakehouse/       ingestion, Spark jobs raw → staging → curated → consumption, quality checks, time travel
observability/   Prometheus, alert rules, Grafana dashboard, OpenTelemetry collector
tests/           integration and e2e tests through the gateway
docs/            ADRs, architecture, API guide, data models, RBAC matrix, reports
.github/         CI: lint, unit + contract tests, frontend build, config validation, integration tests
```

## Getting started

Requirements: Docker with Compose v2 (or `docker-compose`), ~8 GB RAM for the full stack (Spark), `make`.

```bash
make env          # creates .env from .env.example – change every value, JWT_SECRET >= 16 chars
make up           # whole platform (first build takes a few minutes)
make ps           # wait until services are "healthy"
```

Lighter machine: `make up-core` starts everything except Spark and the lakehouse (the UI still works; the
Overview charts and stock-out projections need the Spark jobs).

Open http://localhost:3000 and log in with one of the demo accounts created on first start
(password = `DEMO_USERS_PASSWORD` from `.env`; leave it empty in production to create none):

| User | Role | Sees |
|---|---|---|
| `admin` | admin | everything, can place orders |
| `analyst` | analyst | dashboards, orders, payments (read only) |
| `logistics` | logistics | warehouses, stock-out projections, stock movements |
| `catalog` | catalog_manager | catalog edition (prices) |
| `orders-service` | service_account | used by the orders service for the Saga calls |

| URL | What |
|---|---|
| http://localhost:3000 | Frontend (Overview · Orders · Catalog · Logistics · Observability) |
| http://localhost:8000 | API gateway – e.g. http://localhost:8000/v1/orders/docs |
| http://localhost:3001 | Grafana (dashboard « Market – platform overview ») |
| http://localhost:9090 | Prometheus (alerts tab) |
| http://localhost:16686 | Jaeger (traces) |
| http://localhost:9001 | MinIO console |
| http://localhost:8080 | Spark master |

API walkthrough with curl: [`docs/api/README.md`](docs/api/README.md).

## Useful commands

| Command | What |
|---|---|
| `make lake-batch` | run the lakehouse chain raw → staging → curated → consumption |
| `make lake-report` | copy the latest data-quality report to `docs/reports/` |
| `make time-travel` | Delta Lake history / time travel / restore demo |
| `make explain` | EXPLAIN before/after an index, partition pruning |
| `make backup` | PostgreSQL dump, restore into a scratch DB, row counts compared |
| `make logs s=orders` | follow one service |
| `make down` / `make reset` | stop (keep data) / stop and delete the data volumes |

## Tests

```bash
make install-dev   # local virtualenv with the test dependencies
make test-unit     # unit tests of every service + contract drift checks + Kafka event contracts (no Docker)
make test-int      # integration + e2e through the gateway (stack running)
make lint
```

The CI (`.github/workflows/ci.yml`) runs the same on every push, validates the Compose, Kong, Prometheus and
OpenTelemetry configurations, builds the frontend, then starts the databases + services + gateway and runs the
integration and e2e tests.

## Documentation

- Architecture and resilience: [`docs/architecture/architecture.md`](docs/architecture/architecture.md)
- Decisions: [`docs/adr/`](docs/adr/) (PostgreSQL, MongoDB, lakehouse, streaming, chatbot, product pictures)
- Data models: [`docs/data-models/postgres.md`](docs/data-models/postgres.md), [`docs/data-models/mongo.md`](docs/data-models/mongo.md)
- Security: [`docs/rbac-matrix.md`](docs/rbac-matrix.md)
- Contracts: [`contracts/README.md`](contracts/README.md)

## Tech stack

PostgreSQL · MongoDB · Kafka · Spark Structured Streaming · MinIO · Delta Lake · FastAPI · Strawberry GraphQL · Kong · React · Prometheus · Grafana · OpenTelemetry · Jaeger · Docker Compose
