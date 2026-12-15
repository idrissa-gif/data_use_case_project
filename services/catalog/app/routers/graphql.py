from fastapi import Depends
from strawberry.fastapi import GraphQLRouter

from app.core.database import get_products_collection
from app.repositories.product_repository import ProductRepository
from app.schemas.graphql import schema
from app.security.jwt import Principal, current_principal
from app.services.catalog_service import CatalogService
from app.storage.images import ImageStore


def get_catalog_service() -> CatalogService:
    return CatalogService(ProductRepository(get_products_collection()), ImageStore())


async def get_context(principal: Principal = Depends(current_principal),
                      service: CatalogService = Depends(get_catalog_service)) -> dict:
    # Any authenticated role may read the catalog (401 without a token); writes are checked per mutation.
    return {"principal": principal, "service": service}


router = GraphQLRouter(schema, context_getter=get_context, graphql_ide=None)
