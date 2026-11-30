"""Inventory service: stock per warehouse, Saga reservations, dashboard API (alerts, fill rates)."""
from fastapi import FastAPI

from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.routers import dashboard, inventory

SERVICE = "inventory"
configure_logging(SERVICE)

app = FastAPI(title="Market inventory service", version="1.0.0",
              docs_url="/v1/inventory/docs", openapi_url="/v1/inventory/openapi.json")
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(inventory.router)
app.include_router(dashboard.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
