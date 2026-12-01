# ADR-002 – MongoDB for the product catalog, exposed through GraphQL

- Status: accepted
- Scope: Volet 1 (storage), Volet 3 (catalog service)

## Context

Products do not share one shape: a mug has `capacity_ml` and `color`, a toy has `min_age_years`, a garden item
has `material`. The catalog is read far more than it is written, by screens that each need different fields
(the order form needs id + price, the catalog page needs everything). It does not take part in money or stock
transactions.

## Decision

- Products are documents in MongoDB 7 (`catalog.products`), with a `$jsonSchema` validator on the common
  fields (`product_id` pattern `P000`, `category` enum, integer `price_cents`) and a free `attributes` object.
- Indexes: unique `product_id`, `(category, price_cents)` for filtered listings, text index on `name`.
- The catalog service exposes **GraphQL** (`/v1/graphql`): clients ask for exactly the fields they need;
  `productsByIds` lets the orders service price a whole order in one call.
- Least privilege: the service connects as `catalog_svc` (readWrite on `catalog` only); the lakehouse reads as
  `lake_ro` (read only). The root account is used by nobody at run time.
- Query cost is bounded (depth, alias and token limits) so one request cannot bypass the per-field `limit`.

## Consequences

- Adding a product type with new attributes needs no migration.
- The link with stock (`inventory.stock.product_id`) is not enforced by a foreign key; the orders service
  rejects unknown products (`unknown_product`), and the lakehouse quality checks flag orphans.
- GraphQL errors are returned with HTTP 200 and `errors[].extensions.code`; the codes are the same as in the
  REST services so the UI handles both the same way.

## Alternatives considered

- *JSONB column in PostgreSQL*: workable, but the brief asks for a document store for the flexible catalog and
  GraphQL fits the read patterns.
- *REST for the catalog*: would need several endpoints or over-fetching for the different screens.
