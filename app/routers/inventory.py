from datetime import date
from typing import Any

from fastapi import APIRouter, Query

from ..repositories.inventory import InventoryRepository

router = APIRouter()
repository = InventoryRepository()


@router.get(
    "/api/v1/inventory/warehouses",
    tags=["inventory"],
    summary="List warehouses",
)
def list_warehouses() -> dict[str, Any]:
    """Return warehouse identifiers, display names, and warehouse types."""
    return repository.list_warehouses()


@router.get(
    "/api/v1/inventory/groups",
    tags=["inventory"],
    summary="List ingredient groups",
)
def list_ingredient_groups() -> dict[str, Any]:
    """Return all ingredient-group identifiers and descriptions."""
    return repository.list_ingredient_groups()


@router.get(
    "/api/v1/inventory/ingredients",
    tags=["inventory"],
    summary="List all ingredients",
)
def list_ingredients(
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List ingredient catalog records from insumos, including those without stock."""
    return repository.list_ingredients(search, limit, offset)


@router.get(
    "/api/v1/inventory/presentations",
    tags=["inventory"],
    summary="List ingredient presentations",
)
def list_ingredient_presentations(
    search: str | None = Query(default=None, min_length=1, max_length=100),
    item_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List ingredient presentations with their ingredient names and units."""
    return repository.list_ingredient_presentations(
        search, item_id, limit, offset
    )


@router.get(
    "/api/v1/inventory/stock",
    tags=["inventory"],
    summary="Get current ingredient stock",
)
def list_inventory_stock(
    warehouse_id: str | None = None,
    item_id: str | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Read current balances from acumuladoinsumos, joined to ingredient/warehouse labels."""
    return repository.list_inventory_stock(
        warehouse_id, item_id, search, limit, offset
    )


@router.get(
    "/api/v1/inventory/stock/ingredients",
    tags=["inventory"],
    summary="List ingredient stock totals across warehouses",
)
def list_inventory_stock_ingredients(
    warehouse_id: str | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Return one stock total per ingredient, with its number of warehouses."""
    return repository.list_inventory_stock_ingredients(
        warehouse_id, search, limit, offset
    )


@router.get(
    "/api/v1/inventory/stock/ingredients/{item_id}/warehouses",
    tags=["inventory"],
    summary="List an ingredient's stock by warehouse",
)
def list_inventory_stock_warehouses(
    item_id: str,
    warehouse_id: str | None = None,
) -> dict[str, Any]:
    """Return warehouse-level stock rows for one ingredient."""
    return repository.list_inventory_stock_warehouses(item_id, warehouse_id)


@router.get(
    "/api/v1/inventory/stock-targets",
    tags=["inventory"],
    summary="Get configured stock targets",
)
def list_stock_targets(
    warehouse_id: str | None = None,
    item_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Return min/ideal/max targets, retaining presentation-level rows."""
    return repository.list_stock_targets(warehouse_id, item_id, limit, offset)


@router.get(
    "/api/v1/inventory/movements",
    tags=["inventory"],
    summary="List ingredient inventory movements",
)
def list_inventory_movements(
    from_date: date | None = None,
    to_date: date | None = None,
    warehouse_id: str | None = None,
    item_id: str | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Read dated movements from movsinv, including check/purchase references."""
    return repository.list_inventory_movements(
        from_date, to_date, warehouse_id, item_id, search, limit, offset
    )


@router.get(
    "/api/v1/inventory/warehouse-movements",
    tags=["inventory"],
    summary="List warehouse ingredient movements",
)
def list_warehouse_movements(
    from_date: date | None = None,
    to_date: date | None = None,
    warehouse_id: str | None = None,
    item_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Read movements entered through movtosalmacen with presentation labels."""
    return repository.list_warehouse_movements(
        from_date, to_date, warehouse_id, item_id, limit, offset
    )
