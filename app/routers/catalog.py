from typing import Any, Literal

from fastapi import APIRouter, Query

from ..repositories.catalog import CatalogRepository

router = APIRouter()
repository = CatalogRepository()


@router.get(
    "/api/v1/catalog/groups",
    tags=["catalog"],
    summary="List product groups",
)
def list_product_groups() -> dict[str, Any]:
    """Return product-group identifiers and descriptions."""
    return repository.list_product_groups()


@router.get(
    "/api/v1/catalog/products",
    tags=["catalog"],
    summary="Search the product catalog",
)
def list_products(
    search: str | None = Query(default=None, min_length=1, max_length=100),
    group_id: str | None = None,
    available_for: Literal[
        "quick", "delivery", "dine_in", "cedis", "online_menu", "kiosk"
    ]
    | None = None,
    include_suspended: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Search products by name, PLU, group, sales channel, or suspension status."""
    return repository.list_products(
        search, group_id, available_for, include_suspended, limit, offset
    )


@router.get(
    "/api/v1/reference/payment-methods",
    tags=["reference"],
    summary="List visible payment methods",
)
def list_payment_methods() -> dict[str, Any]:
    """Return payment-method labels and public behavior flags, not account data."""
    return repository.list_payment_methods()
