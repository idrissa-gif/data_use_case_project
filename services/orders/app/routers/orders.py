from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.routers.deps import get_order_service
from app.schemas.order import CustomerOut, OrderCreate, OrderOut, OrderStats, OrderSummary, Status
from app.security.jwt import require_roles
from app.services.order_service import OrderService, OrderView

router = APIRouter(tags=["orders"])
READ = Depends(require_roles("analyst", "logistics", "service_account"))


def _out(v: OrderView) -> OrderOut:
    return OrderOut(**OrderSummary.model_validate(v.order).model_dump(),
                    items=[i for i in v.items])


@router.post("/v1/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_roles("service_account"))],
             summary="Place an order (Saga: reserve stock, charge, commit or compensate)",
             responses={200: {"description": "Idempotent replay: order already created with this key"},
                        409: {"description": "insufficient_stock"}, 503: {"description": "a downstream service is down"}})
def place_order(body: OrderCreate, request: Request, response: Response,
                idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=100),
                svc: OrderService = Depends(get_order_service)):
    view, created = svc.place_order(body.customer_id, [(i.product_id, i.quantity) for i in body.items],
                                    idempotency_key, getattr(request.state, "request_id", None))
    if not created:
        response.status_code = status.HTTP_200_OK
    return _out(view)


@router.get("/v1/orders", response_model=list[OrderSummary], dependencies=[READ])
def search_orders(customer_id: int | None = None, status: Status | None = None,
                  limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                  svc: OrderService = Depends(get_order_service)):
    return svc.repo.search(customer_id, status, limit, offset)


@router.get("/v1/orders/stats", response_model=OrderStats, dependencies=[Depends(require_roles("analyst", "logistics"))],
            summary="Counts by status, recent revenue and the per-minute windows computed by Spark")
def stats(hours: int = Query(24, ge=1, le=720), window_minutes: int = Query(60, ge=1, le=1440),
          svc: OrderService = Depends(get_order_service)):
    return OrderStats(hours=hours, windows=svc.repo.window_stats(window_minutes), **svc.repo.stats(hours))


@router.get("/v1/orders/{order_id}", response_model=OrderOut, dependencies=[READ])
def get_order(order_id: str, svc: OrderService = Depends(get_order_service)):
    return _out(svc.get(order_id))


@router.get("/v1/customers", response_model=list[CustomerOut], dependencies=[Depends(require_roles("analyst", "service_account"))],
            summary="Customers (no e-mail: PII stays in the orders schema)")
def customers(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
              svc: OrderService = Depends(get_order_service)):
    return svc.repo.list_customers(limit, offset)
