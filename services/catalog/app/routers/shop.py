"""Public storefront: read-only product list for visitors who are not signed in.

Only what a shopper needs (name, category, price, picture). No stock quantities and no write path.
Kong rate-limits these routes by IP.
"""
from fastapi import APIRouter, Depends, Query

from app.routers.graphql import get_catalog_service
from app.schemas.graphql import Product
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/v1/shop", tags=["shop"])


def _card(doc: dict) -> dict:
    p = Product.of(doc)
    return {"product_id": p.product_id, "name": p.name, "category": p.category,
            "price_cents": p.price_cents, "image_url": p.image_url}


@router.get("/products", summary="Products for the storefront (public, read-only)")
def products(category: str | None = Query(None, max_length=40), q: str | None = Query(None, max_length=60),
             max_price: int | None = Query(None, ge=0, le=10_000_000),
             limit: int = Query(24, ge=1, le=60), offset: int = Query(0, ge=0, le=10_000),
             svc: CatalogService = Depends(get_catalog_service)):
    items, total = svc.search(category=category, search=q, max_price=max_price, limit=limit, offset=offset)
    return {"items": [_card(d) for d in items], "total": total}


@router.get("/categories", summary="Category names (public)")
def categories(svc: CatalogService = Depends(get_catalog_service)):
    return {"categories": svc.repo.categories()}
