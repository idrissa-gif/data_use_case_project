"""Orders service: order placement (Saga orchestrator) and order history, PostgreSQL schema `orders`."""
from fastapi import FastAPI

from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.routers import orders, shop

SERVICE = "orders"
configure_logging(SERVICE)

app = FastAPI(title="Market orders service", version="1.0.0",
              docs_url="/v1/orders/docs", openapi_url="/v1/orders/openapi.json")
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(orders.router)
app.include_router(shop.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
