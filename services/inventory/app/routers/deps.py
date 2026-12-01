from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.events import get_publisher
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.stock_repository import StockRepository
from app.services.inventory_service import InventoryService


def get_inventory_service(db: Session = Depends(get_db)) -> InventoryService:
    return InventoryService(StockRepository(db), get_publisher())


def get_analytics(db: Session = Depends(get_db)) -> AnalyticsRepository:
    return AnalyticsRepository(db)
