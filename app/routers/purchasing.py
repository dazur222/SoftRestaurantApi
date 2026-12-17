from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..repositories.purchasing import PurchasingRepository

router = APIRouter()
repository = PurchasingRepository()


@router.get(
    "/api/v1/suppliers",
    tags=["purchasing"],
    summary="List suppliers",
)
def list_suppliers(
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Search supplier identifiers and names without returning contact/banking data."""
    return repository.list_suppliers(search, limit, offset)


@router.get(
    "/api/v1/purchases",
    tags=["purchasing"],
    summary="List applied purchases",
)
def list_purchases(
    from_date: date | None = None,
    to_date: date | None = None,
    supplier_id: str | None = None,
    cancelled: bool | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List purchase headers with supplier names and optional filters."""
    return repository.list_purchases(
        from_date, to_date, supplier_id, cancelled, limit, offset
    )


@router.get(
    "/api/v1/purchases/orders",
    tags=["purchasing"],
    summary="List purchase orders",
)
def list_purchase_orders(
    from_date: date | None = None,
    to_date: date | None = None,
    supplier_id: str | None = None,
    cancelled: bool | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List purchase-order headers separately from applied purchases."""
    return repository.list_purchase_orders(
        from_date, to_date, supplier_id, cancelled, limit, offset
    )


@router.get(
    "/api/v1/purchases/orders/{order_id}",
    tags=["purchasing"],
    summary="Get a purchase order with ingredient lines",
)
def get_purchase_order(order_id: int) -> dict[str, Any]:
    """Return one purchase order and its ingredient/presentation lines."""
    order = repository.get_purchase_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return order


@router.get(
    "/api/v1/purchases/{purchase_id}",
    tags=["purchasing"],
    summary="Get an applied purchase with ingredient lines",
)
def get_purchase(purchase_id: int) -> dict[str, Any]:
    """Return one applied purchase and its ingredient/warehouse lines."""
    purchase = repository.get_purchase(purchase_id)
    if purchase is None:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase
