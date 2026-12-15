"""Product pictures: upload and removal (catalog_manager or admin). Reading goes through GraphQL `imageUrl`."""
from fastapi import APIRouter, Depends, UploadFile

from app.core.config import get_settings
from app.exceptions.errors import BadRequest
from app.routers.graphql import get_catalog_service
from app.schemas.graphql import Product
from app.security.jwt import require_roles
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/v1/products", tags=["images"], dependencies=[Depends(require_roles("catalog_manager"))])


def _out(doc: dict) -> dict:
    p = Product.of(doc)
    return {"product_id": p.product_id, "image_url": p.image_url}


@router.post("/{product_id}/image", summary="Upload or replace the picture (JPEG, PNG or WebP, 900 KB max)")
async def upload(product_id: str, file: UploadFile, svc: CatalogService = Depends(get_catalog_service)):
    limit = get_settings().image_max_bytes
    data = await file.read(limit + 1)      # never buffer more than the limit
    if len(data) > limit:
        raise BadRequest(f"image larger than {limit // 1000} KB", code="image_too_large")
    return _out(svc.set_image(product_id, data))


@router.delete("/{product_id}/image", summary="Remove the picture")
def remove(product_id: str, svc: CatalogService = Depends(get_catalog_service)):
    return _out(svc.remove_image(product_id))
