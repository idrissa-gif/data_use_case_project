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
| Services & APIs | Kong, auth, orders, inventory, payments, catalog | Microservices, each owning its data; REST + GraphQL, contract-first, versioned |
| Consumers | React frontend, BI teams | Live dashboard and API access, controlled by RBAC |

### Microservices

| Service | API | Data | Calls |
|---|---|---|---|
| orders | REST `/v1/orders` | PostgreSQL schema `orders` | catalog, inventory, payments |
| inventory | REST `/v1/inventory`, `/v1/warehouses` | PostgreSQL schema `inventory` | – |
| payments | REST `/v1/payments` (refuses > 200 €) | PostgreSQL schema `payments` | – |
| catalog | GraphQL `/v1/graphql` | MongoDB `catalog` | – |
| auth | REST `/v1/auth`, `/v1/admin` | PostgreSQL schema `auth` | – |

Rules: one PostgreSQL role per schema, no cross-service table access, no cross-service foreign keys (`product_id`/`order_id` are checked in code), prices in cents.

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
docs/            ADRs, architecture, API docs, data models
frontend/        5-tab dashboard
gateway/kong/    API gateway config
services/        orders, inventory, payments, catalog, auth
db/              PostgreSQL + MongoDB init, migrations, seeds, backup
kafka/           topic creation
streaming/       producers + Spark Structured Streaming jobs
lakehouse/       ingestion, Spark jobs, quality checks, catalog, MinIO zones
observability/   Prometheus, Grafana, OpenTelemetry, alert rules
tests/           integration and e2e
.github/         CI
```

## Getting started

```bash
cp .env.example .env   # set real values, never commit .env
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:3000 | Frontend |
| http://localhost:8000 | API gateway |
| http://localhost:3001 | Grafana |
| http://localhost:9090 | Prometheus |
| http://localhost:9001 | MinIO console |
| http://localhost:8080 | Spark master |

## Tech stack

PostgreSQL · MongoDB · Kafka · Spark Structured Streaming · MinIO · Delta Lake · FastAPI · GraphQL · Kong · Prometheus · Grafana · OpenTelemetry · Docker Compose
