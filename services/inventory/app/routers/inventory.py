from fastapi import APIRouter, Depends, Query

from app.routers.deps import get_inventory_service
from app.schemas.inventory import AdjustRequest, ReservationOut, ReserveRequest, StockOut
from app.security.jwt import require_roles
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/v1/inventory", tags=["inventory"])
READ = Depends(require_roles("analyst", "logistics", "catalog_manager", "service_account"))
SAGA = Depends(require_roles("service_account"))


@router.get("", response_model=list[StockOut], dependencies=[READ])
def search_stock(product_id: str | None = None, warehouse_id: int | None = None,
                 low_only: bool = Query(False, description="Only lines at or below their reorder level"),
                 limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
                 svc: InventoryService = Depends(get_inventory_service)):
    return svc.repo.search(product_id, warehouse_id, low_only, limit, offset)


@router.patch("/{product_id}/{warehouse_id}", response_model=StockOut,
              dependencies=[Depends(require_roles("logistics"))])
def adjust_stock(product_id: str, warehouse_id: int, body: AdjustRequest,
                 svc: InventoryService = Depends(get_inventory_service)):
    return svc.adjust(product_id, warehouse_id, body.delta)


@router.post("/reservations", response_model=ReservationOut, status_code=201, dependencies=[SAGA],
             summary="Reserve every line of an order (all-or-nothing, idempotent per order_id)")
def reserve(body: ReserveRequest, svc: InventoryService = Depends(get_inventory_service)):
    rows = svc.reserve(body.order_id, [(i.product_id, i.quantity) for i in body.items])
    return ReservationOut(order_id=body.order_id, items=rows)


@router.post("/reservations/{order_id}/release", response_model=ReservationOut, dependencies=[SAGA],
             summary="Saga compensation: give reserved units back")
def release(order_id: str, svc: InventoryService = Depends(get_inventory_service)):
    return ReservationOut(order_id=order_id, items=svc.release(order_id))


@router.post("/reservations/{order_id}/commit", response_model=ReservationOut, dependencies=[SAGA],
             summary="Payment succeeded: remove reserved units from stock")
def commit(order_id: str, svc: InventoryService = Depends(get_inventory_service)):
    return ReservationOut(order_id=order_id, items=svc.commit(order_id))
