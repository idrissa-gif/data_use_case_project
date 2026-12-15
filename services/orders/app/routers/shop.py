"""Customer side: a signed-in shopper orders for themselves and sees only their own orders."""
from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.exceptions.errors import Forbidden
from app.routers.deps import get_order_service
from app.routers.orders import _out
from app.schemas.order import OrderOut, ShopOrderCreate
from app.security.jwt import Principal, require_roles
from app.services.order_service import OrderService

router = APIRouter(prefix="/v1/shop", tags=["shop"])
CUSTOMER = Depends(require_roles("customer"))


def _customer_id(principal: Principal) -> int:
    if principal.customer_id is None:
        raise Forbidden("this token does not belong to a shop customer")
    return principal.customer_id


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED,
             summary="Place an order for the signed-in customer (same Saga as /v1/orders)",
             responses={200: {"description": "Idempotent replay: order already created with this key"},
                        409: {"description": "insufficient_stock"}, 503: {"description": "a downstream service is down"}})
def place_my_order(body: ShopOrderCreate, request: Request, response: Response,
                   idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=100),
                   principal: Principal = CUSTOMER, svc: OrderService = Depends(get_order_service)):
    cid = _customer_id(principal)
    # The key is scoped to the customer, so one customer can never replay or read another one's order.
    svc.repo.ensure_customer(cid, principal.subject, principal.name or principal.subject)
    view, created = svc.place_order(cid, [(i.product_id, i.quantity) for i in body.items],
                                    f"c{cid}:{idempotency_key}", getattr(request.state, "request_id", None))
    if not created:
        response.status_code = status.HTTP_200_OK
    return _out(view)


@router.get("/orders", response_model=list[OrderOut], summary="My orders, newest first")
def my_orders(limit: int = Query(20, ge=1, le=100), principal: Principal = CUSTOMER,
              svc: OrderService = Depends(get_order_service)):
    return [_out(svc.view(o)) for o in svc.repo.search(_customer_id(principal), None, limit, 0)]
