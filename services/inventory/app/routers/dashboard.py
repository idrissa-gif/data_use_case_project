"""Dashboard API: warehouse fill rates and the alerts / projections computed by Spark Structured Streaming."""
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.repositories.analytics_repository import AnalyticsRepository
from app.routers.deps import get_analytics
from app.schemas.inventory import AlertOut, AlertSummary, ProjectionOut, WarehouseFill
from app.security.jwt import require_roles

router = APIRouter(tags=["dashboard"])
DASHBOARD = Depends(require_roles("analyst", "logistics", "catalog_manager"))
AlertKind = Literal["stock_out_risk", "payment_failure", "order_spike", "abandoned_cart", "warehouse_saturation"]


@router.get("/v1/warehouses", response_model=list[WarehouseFill], dependencies=[DASHBOARD],
            summary="Fill rate per warehouse (saturation above 90 %)")
def warehouses(repo: AnalyticsRepository = Depends(get_analytics)):
    return repo.warehouse_fill()


@router.get("/v1/alerts", response_model=list[AlertOut], dependencies=[DASHBOARD])
def alerts(kind: AlertKind | None = None, since_minutes: int = Query(60, ge=1, le=10080),
           limit: int = Query(100, ge=1, le=1000), repo: AnalyticsRepository = Depends(get_analytics)):
    return repo.alerts(kind, since_minutes, limit)


@router.get("/v1/alerts/summary", response_model=AlertSummary, dependencies=[DASHBOARD])
def alert_summary(since_minutes: int = Query(60, ge=1, le=10080), repo: AnalyticsRepository = Depends(get_analytics)):
    return AlertSummary(since_minutes=since_minutes, counts=repo.alert_counts(since_minutes))


@router.get("/v1/inventory-projections", response_model=list[ProjectionOut], dependencies=[DASHBOARD],
            summary="Projected minutes before stock-out, most urgent first")
def projections(limit: int = Query(50, ge=1, le=500), repo: AnalyticsRepository = Depends(get_analytics)):
    return repo.projections(limit)
