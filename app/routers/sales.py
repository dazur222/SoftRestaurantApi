from datetime import date
from typing import Any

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
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List check headers with optional date and status filters."""
    return repository.list_sales(
        from_date, to_date, paid, cancelled, limit, offset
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
