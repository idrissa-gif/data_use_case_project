"""Payments service: authorises order payments (simulated), one PostgreSQL schema `payments`."""
from fastapi import FastAPI

from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.routers import payments

SERVICE = "payments"
configure_logging(SERVICE)

app = FastAPI(title="Market payments service", version="1.0.0",
              docs_url="/v1/payments/docs", openapi_url="/v1/payments/openapi.json")
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(payments.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
