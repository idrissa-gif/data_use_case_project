"""Catalog service: products in MongoDB (flexible attributes per category), exposed through GraphQL."""
from fastapi import FastAPI

from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.routers import graphql, images, shop

SERVICE = "catalog"
configure_logging(SERVICE)

app = FastAPI(title="Market catalog service", version="1.0.0", docs_url=None, openapi_url=None)
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(graphql.router, prefix="/v1/graphql")
app.include_router(images.router)
app.include_router(shop.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
