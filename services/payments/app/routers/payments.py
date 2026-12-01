from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.events import get_publisher
from app.repositories.payment_repository import PaymentRepository
from app.schemas.payment import ChargeRequest, PaymentOut
from app.security.jwt import require_roles
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/v1/payments", tags=["payments"])


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(PaymentRepository(db), get_publisher())


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_roles("service_account"))],
             summary="Charge an order (refused above 200 EUR). Idempotent per order_id.")
def charge(body: ChargeRequest, response: Response, svc: PaymentService = Depends(get_payment_service)):
    payment, created = svc.charge(body.order_id, body.amount_cents)
    if not created:
        response.status_code = status.HTTP_200_OK
    return payment


@router.get("", response_model=list[PaymentOut],
            dependencies=[Depends(require_roles("analyst", "service_account"))])
def search(order_id: str | None = None, status: Literal["paid", "failed", "refunded"] | None = None,
           limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
           svc: PaymentService = Depends(get_payment_service)):
    return svc.repo.search(order_id, status, limit, offset)


@router.get("/{payment_id}", response_model=PaymentOut,
            dependencies=[Depends(require_roles("analyst", "service_account"))])
def get_payment(payment_id: int, svc: PaymentService = Depends(get_payment_service)):
    return svc.get(payment_id)
