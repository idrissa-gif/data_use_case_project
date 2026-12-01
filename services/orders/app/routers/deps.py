from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from app.clients.downstream import CatalogClient, InventoryClient, PaymentsClient
from app.core.database import get_db
from app.core.events import get_publisher
from app.repositories.order_repository import OrderRepository
from app.services.order_service import OrderService


@lru_cache
def _clients():
    # One client (connection pool + circuit breaker) per downstream service for the whole process.
    return CatalogClient(), InventoryClient(), PaymentsClient()


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    catalog, inventory, payments = _clients()
    return OrderService(OrderRepository(db), catalog, inventory, payments, get_publisher())
