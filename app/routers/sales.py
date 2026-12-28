from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query

from ..repositories.sales import SalesRepository

router = APIRouter()
repository = SalesRepository()


@router.get(
    "/api/v1/sales",
    tags=["sales"],
    summary="List sales checks",
)
def list_sales(
    from_date: date | None = None,
    to_date: date | None = None,
    paid: bool | None = None,
    cancelled: bool | None = None,
    order_by: Literal["date", "total", "folio"] = "date",
    direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List check headers with optional date, status, and ordering filters."""
    return repository.list_sales(
        from_date, to_date, paid, cancelled, order_by, direction, limit, offset
    )


@router.get(
    "/api/v1/sales/summary",
    tags=["sales"],
    summary="Summarize sales by day",
)
def sales_summary(
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = Query(default=90, ge=1, le=366),
) -> dict[str, Any]:
    """Aggregate non-cancelled check counts and amounts by calendar date."""
    result = repository.sales_summary(from_date, to_date, limit)
    return {**result, "limit": limit}


@router.get(
    "/api/v1/sales/products",
    tags=["sales"],
    summary="Rank sold products",
)
def sales_products(
    from_date: date | None = None,
    to_date: date | None = None,
    order_by: Literal["quantity", "revenue"] = "quantity",
    direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=10, ge=1, le=20),
) -> dict[str, Any]:
    """Rank products on non-cancelled checks by quantity or revenue."""
    return repository.sales_products(from_date, to_date, order_by, direction, limit)


@router.get(
    "/api/v1/sales/{folio}",
    tags=["sales"],
    summary="Get a sale with its details and payments",
)
def get_sale(folio: int) -> dict[str, Any]:
    """Return one check, its product lines, and its payment-method totals."""
    sale = repository.get_sale(folio)
    if sale is None:
        raise HTTPException(status_code=404, detail="Sale not found")
    return sale
