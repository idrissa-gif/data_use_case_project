"""GraphQL schema (contract: contracts/schema.graphql). Field names are camelCase on the wire."""
from datetime import datetime

import strawberry
from strawberry.extensions import MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter
from strawberry.permission import BasePermission
from strawberry.scalars import JSON
from strawberry.types import Info

from app.core.config import get_settings
from app.exceptions.errors import AppError
from app.models.product import FIELDS


class CanEditCatalog(BasePermission):
    message = "forbidden: catalog_manager or admin role required"

    def has_permission(self, source, info: Info, **kwargs) -> bool:
        return info.context["principal"].role in ("admin", "catalog_manager")


@strawberry.type
class Product:
    product_id: str
    name: str
    category: str
    price_cents: int
    attributes: JSON
    image_url: str | None = None
    created_at: datetime | None = None

    @staticmethod
    def of(doc: dict | None) -> "Product | None":
        if doc is None:
            return None
        key = doc.get("image_key")
        url = f"{get_settings().media_prefix}/{key}" if key else None
        return Product(**{k: doc.get(k) for k in FIELDS if k != "attributes"}, attributes=doc.get("attributes") or {},
                       image_url=url)


@strawberry.type
class ProductPage:
    items: list[Product]
    total: int


@strawberry.input
class ProductInput:
    product_id: str
    name: str
    category: str
    price_cents: int
    attributes: JSON | None = None


@strawberry.input
class ProductUpdateInput:
    name: str | None = None
    category: str | None = None
    price_cents: int | None = None
    attributes: JSON | None = None


def _svc(info: Info):
    return info.context["service"]


def _run(fn, *args, **kwargs):
    """Business errors become GraphQL errors carrying the same code as the REST services."""
    try:
        return fn(*args, **kwargs)
    except AppError as exc:
        raise strawberry.exceptions.StrawberryGraphQLError(exc.message, extensions={"code": exc.code}) from exc


@strawberry.type
class Query:
    @strawberry.field
    def products(self, info: Info, category: str | None = None, search: str | None = None,
                 min_price: int | None = None, max_price: int | None = None,
                 limit: int = 50, offset: int = 0) -> ProductPage:
        items, total = _run(_svc(info).search, category, search, min_price, max_price, limit, offset)
        return ProductPage(items=[Product.of(d) for d in items], total=total)

    @strawberry.field
    def product(self, info: Info, product_id: str) -> Product | None:
        return Product.of(_svc(info).get(product_id))

    @strawberry.field(description="Batch lookup used by the orders service to price an order")
    def products_by_ids(self, info: Info, ids: list[str]) -> list[Product]:
        return [Product.of(d) for d in _run(_svc(info).get_many, ids)]

    @strawberry.field
    def categories(self, info: Info) -> list[str]:
        return _svc(info).repo.categories()


@strawberry.type
class Mutation:
    @strawberry.mutation(permission_classes=[CanEditCatalog])
    def create_product(self, info: Info, input: ProductInput) -> Product:
        return Product.of(_run(_svc(info).create, input.product_id, input.name, input.category,
                               input.price_cents, input.attributes))

    @strawberry.mutation(permission_classes=[CanEditCatalog])
    def update_product(self, info: Info, product_id: str, input: ProductUpdateInput) -> Product:
        return Product.of(_run(_svc(info).update, product_id, {
            "name": input.name, "category": input.category, "price_cents": input.price_cents,
            "attributes": input.attributes}))

    @strawberry.mutation(permission_classes=[CanEditCatalog])
    def delete_product(self, info: Info, product_id: str) -> bool:
        return _run(_svc(info).delete, product_id)


# Bound the cost of a single request: aliasing `products(limit: 200)` 100 times or deeply nested
# queries would otherwise bypass the per-field limits.
schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=[
    QueryDepthLimiter(max_depth=6), MaxAliasesLimiter(max_alias_count=10), MaxTokensLimiter(max_token_count=1000)])
