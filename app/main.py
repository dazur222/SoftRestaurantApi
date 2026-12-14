import base64
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterator, Literal
from uuid import UUID

import pyodbc
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, status

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SoftRestaurant Read-Only API",
    description=(
        "Read-only sales, catalog, inventory, and purchasing endpoints for "
        "SoftRestaurant. Endpoints are publicly accessible."
    ),
    version="1.0.0",
)


def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


def _connection_string() -> str:
    required = ("DB_SERVER", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")

    return (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={_odbc_value(os.environ['DB_SERVER'])};"
        f"DATABASE={_odbc_value(os.environ['DB_NAME'])};"
        f"UID={_odbc_value(os.environ['DB_USER'])};"
        f"PWD={_odbc_value(os.environ['DB_PASSWORD'])};"
        "Encrypt=yes;TrustServerCertificate=yes;Connection Timeout=5;"
    )


@contextmanager
def database_connection() -> Iterator[pyodbc.Connection]:
    try:
        connection = pyodbc.connect(_connection_string(), timeout=5)
    except (pyodbc.Error, RuntimeError) as exc:
        logger.exception("Could not connect to the SoftRestaurant database")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable or not configured",
        ) from exc

    try:
        yield connection
    except pyodbc.Error as exc:
        logger.exception("SoftRestaurant database query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database query failed",
        ) from exc
    finally:
        connection.close()


def _json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, UUID):
        return str(value)
    return value


def _fetch_rows(sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with database_connection() as connection:
        cursor = connection.cursor()
        cursor.execute(sql, *parameters)
        names = [column[0] for column in cursor.description]
        return [
            {name: _json_value(value) for name, value in zip(names, row)}
            for row in cursor.fetchall()
        ]


def _date_filters(
    column: str, from_date: date | None, to_date: date | None
) -> tuple[list[str], list[Any]]:
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="from_date must be on or before to_date",
        )

    clauses: list[str] = []
    parameters: list[Any] = []
    if from_date is not None:
        clauses.append(f"{column} >= ?")
        parameters.append(from_date)
    if to_date is not None:
        clauses.append(f"{column} < DATEADD(day, 1, ?)")
        parameters.append(to_date)
    return clauses, parameters


def _page_result(
    items: list[dict[str, Any]], total: int, limit: int, offset: int
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }


@app.get("/health", tags=["service"], summary="Check API liveness")
def health() -> dict[str, str]:
    """Return liveness without exposing database or configuration details."""
    return {"status": "ok"}


@app.get(
    "/api/v1/status",
    tags=["service"],
    summary="Check database connectivity",
)
def database_status() -> dict[str, str]:
    """Run a lightweight query to check the configured database connection."""
    _fetch_rows("SELECT 1 AS connected")
    return {"status": "ok", "database": "connected"}


@app.get(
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
    clauses, parameters = _date_filters("h.fecha", from_date, to_date)
    if paid is not None:
        clauses.append("ISNULL(h.pagado, 0) = ?")
        parameters.append(paid)
    if cancelled is not None:
        clauses.append("ISNULL(h.cancelado, 0) = ?")
        parameters.append(cancelled)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""

    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.cheques h{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT h.folio, h.seriefolio, h.numcheque, h.fecha, h.cierre,
               h.mesa, h.nopersonas, h.idmesero, h.pagado, h.cancelado,
               h.total, h.subtotal, h.descuento, h.tipodeservicio,
               h.idarearestaurant, h.idempresa, h.idturno
        FROM dbo.cheques h{where}
        ORDER BY h.fecha DESC, h.folio DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses, parameters = _date_filters("h.fecha", from_date, to_date)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    items = _fetch_rows(
        f"""
        SELECT TOP (?) CONVERT(date, h.fecha) AS sale_date,
               COUNT_BIG(*) AS check_count,
               SUM(CASE WHEN ISNULL(h.cancelado, 0) = 0 THEN 1 ELSE 0 END) AS active_check_count,
               SUM(CASE WHEN ISNULL(h.cancelado, 0) = 0
                              AND ISNULL(h.pagado, 0) = 1
                        THEN 1 ELSE 0 END) AS paid_count,
               SUM(CASE WHEN ISNULL(h.cancelado, 0) = 1 THEN 1 ELSE 0 END) AS cancelled_count,
               SUM(CASE WHEN ISNULL(h.cancelado, 0) = 0
                        THEN ISNULL(h.total, 0) ELSE 0 END) AS gross_total,
               SUM(CASE WHEN ISNULL(h.cancelado, 0) = 0
                              AND ISNULL(h.pagado, 0) = 1
                        THEN ISNULL(h.total, 0) ELSE 0 END) AS paid_total
        FROM dbo.cheques h{where}
        GROUP BY CONVERT(date, h.fecha)
        ORDER BY sale_date DESC
        """,
        (limit, *parameters),
    )
    return {"items": items, "count": len(items), "limit": limit}


@app.get(
    "/api/v1/sales/{folio}",
    tags=["sales"],
    summary="Get a sale with its details and payments",
)
def get_sale(folio: int) -> dict[str, Any]:
    """Return one check, its product lines, and its payment-method totals."""
    headers = _fetch_rows(
        """
        SELECT h.folio, h.seriefolio, h.numcheque, h.fecha, h.cierre,
               h.mesa, h.nopersonas, h.idmesero, h.pagado, h.cancelado,
               h.total, h.subtotal, h.subtotalsinimpuestos, h.descuento,
               h.descuentoimporte, h.totalimpuesto1, h.totalimpuestod1,
               h.totalimpuestod2, h.totalimpuestod3, h.propina, h.cargo,
               h.totalconcargo, h.tipodeservicio, h.idarearestaurant,
               h.idempresa, h.idturno
        FROM dbo.cheques h
        WHERE h.folio = ?
        """,
        (folio,),
    )
    if not headers:
        raise HTTPException(status_code=404, detail="Sale not found")

    items = _fetch_rows(
        """
        SELECT d.foliodet, d.movimiento, d.comanda, d.idproducto,
               p.descripcion AS product_description, d.cantidad, d.precio,
               d.preciosinimpuestos, d.descuento, d.impuesto1, d.impuesto2,
               d.impuesto3, d.modificador, d.mitad, d.hora
        FROM dbo.cheqdet d
        LEFT JOIN dbo.productos p ON p.idproducto = d.idproducto
        WHERE d.foliodet = ?
        ORDER BY d.movimiento
        """,
        (folio,),
    )
    payments = _fetch_rows(
        """
        SELECT p.idformadepago, f.descripcion AS payment_method,
               p.importe, p.propina, p.tipodecambio
        FROM dbo.chequespagos p
        LEFT JOIN dbo.formasdepago f ON f.idformadepago = p.idformadepago
        WHERE p.folio = ?
        """,
        (folio,),
    )
    return {"sale": headers[0], "items": items, "payments": payments}


@app.get(
    "/api/v1/catalog/groups",
    tags=["catalog"],
    summary="List product groups",
)
def list_product_groups() -> dict[str, Any]:
    """Return product-group identifiers and descriptions."""
    items = _fetch_rows(
        """
        SELECT g.idgrupo, g.descripcion, g.clasificacion, g.prioridad,
               COUNT(p.idproducto) AS product_count
        FROM dbo.grupos g
        LEFT JOIN dbo.productos p ON p.idgrupo = g.idgrupo
        GROUP BY g.idgrupo, g.descripcion, g.clasificacion, g.prioridad
        ORDER BY g.descripcion, g.idgrupo
        """
    )
    return {"items": items, "count": len(items)}


@app.get(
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
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Search products by name, PLU, group, or enabled sales channel."""
    clauses: list[str] = []
    parameters: list[Any] = []
    if search is not None:
        clauses.append(
            "(p.descripcion LIKE ? OR p.nombrecorto LIKE ? OR p.plu LIKE ?)"
        )
        pattern = f"%{search}%"
        parameters.extend((pattern, pattern, pattern))
    if group_id is not None:
        clauses.append("p.idgrupo = ?")
        parameters.append(group_id)
    channel_columns = {
        "quick": "p.usarrapido",
        "delivery": "p.usardomicilio",
        "dine_in": "p.usarcomedor",
        "cedis": "p.usarcedis",
        "online_menu": "p.usarmenuelectronico",
        "kiosk": "p.visible_kiosko",
    }
    if available_for is not None:
        clauses.append(f"ISNULL({channel_columns[available_for]}, 0) = 1")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.productos p{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT p.idproducto, p.descripcion, p.nombrecorto, p.plu, p.idgrupo,
               g.descripcion AS group_description, p.nofacturable,
               p.usarcomedor, p.usardomicilio, p.usarrapido, p.usarcedis,
               p.usarmenuelectronico, p.visible_menu, p.visible_kiosko
        FROM dbo.productos p
        LEFT JOIN dbo.grupos g ON g.idgrupo = p.idgrupo
        {where}
        ORDER BY p.descripcion, p.idproducto
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
    "/api/v1/reference/payment-methods",
    tags=["reference"],
    summary="List visible payment methods",
)
def list_payment_methods() -> dict[str, Any]:
    """Return payment-method labels and public behavior flags, not account data."""
    items = _fetch_rows(
        """
        SELECT idformadepago, descripcion, tipo, visible, aceptapropina,
               subtipo, nofacturable
        FROM dbo.formasdepago
        WHERE ISNULL(visible, 0) = 1
        ORDER BY prioridadboton, descripcion, idformadepago
        """
    )
    return {"items": items, "count": len(items)}


@app.get(
    "/api/v1/inventory/warehouses",
    tags=["inventory"],
    summary="List warehouses",
)
def list_warehouses() -> dict[str, Any]:
    """Return warehouse identifiers, display names, and warehouse types."""
    items = _fetch_rows(
        """
        SELECT idalmacen, nombre, tipo
        FROM dbo.almacen
        ORDER BY nombre, idalmacen
        """
    )
    return {"items": items, "count": len(items)}


@app.get(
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
    clauses: list[str] = []
    parameters: list[Any] = []
    if search is not None:
        clauses.append("(i.idinsumo LIKE ? OR i.descripcion LIKE ?)")
        pattern = f"%{search}%"
        parameters.extend((pattern, pattern))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.insumos i{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT i.idinsumo, i.descripcion, i.idgruposi, i.unidad,
               i.elaborado, i.rendimientoelaborado, i.minutosalerta,
               i.minutospreparacion
        FROM dbo.insumos i{where}
        ORDER BY i.descripcion, i.idinsumo
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
    "/api/v1/inventory/stock",
    tags=["inventory"],
    summary="Get current ingredient stock",
)
def list_inventory_stock(
    warehouse_id: str | None = None,
    item_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Read current balances from acumuladoinsumos, joined to ingredient/warehouse labels."""
    clauses: list[str] = []
    parameters: list[Any] = []
    if warehouse_id is not None:
        clauses.append("a.idalmacen = ?")
        parameters.append(warehouse_id)
    if item_id is not None:
        clauses.append("a.idinsumo = ?")
        parameters.append(item_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.acumuladoinsumos a{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT a.idinsumo, i.descripcion AS ingredient_description,
               a.idalmacen, w.nombre AS warehouse_name, a.existencia
        FROM dbo.acumuladoinsumos a
        LEFT JOIN dbo.insumos i ON i.idinsumo = a.idinsumo
        LEFT JOIN dbo.almacen w ON w.idalmacen = a.idalmacen
        {where}
        ORDER BY w.nombre, i.descripcion, a.idinsumo
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses: list[str] = []
    parameters: list[Any] = []
    if warehouse_id is not None:
        clauses.append("s.idalmacen = ?")
        parameters.append(warehouse_id)
    if item_id is not None:
        clauses.append("s.idinsumo = ?")
        parameters.append(item_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.stockinsumos s{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT s.idinsumo, i.descripcion AS ingredient_description,
               s.idinsumospresentaciones AS presentation_id,
               s.idalmacen, w.nombre AS warehouse_name,
               s.stockminimo, s.stockideal, s.stockmaximo
        FROM dbo.stockinsumos s
        LEFT JOIN dbo.insumos i ON i.idinsumo = s.idinsumo
        LEFT JOIN dbo.almacen w ON w.idalmacen = s.idalmacen
        {where}
        ORDER BY w.nombre, i.descripcion, s.idinsumospresentaciones
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
    "/api/v1/inventory/movements",
    tags=["inventory"],
    summary="List ingredient inventory movements",
)
def list_inventory_movements(
    from_date: date | None = None,
    to_date: date | None = None,
    warehouse_id: str | None = None,
    item_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Read dated movements from movsinv, including check/purchase references."""
    clauses, parameters = _date_filters("m.fecha", from_date, to_date)
    if warehouse_id is not None:
        clauses.append("m.idalmacen = ?")
        parameters.append(warehouse_id)
    if item_id is not None:
        clauses.append("m.idinsumo = ?")
        parameters.append(item_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.movsinv m{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT m.fecha, m.foliocheque AS sale_folio, m.movto AS movement_number,
               m.idcompra AS purchase_id, m.traspaso AS transfer_id,
               m.invfisico AS physical_count, m.idconcepto,
               c.descripcion AS concept_description, m.idinsumo,
               i.descripcion AS ingredient_description, m.costo, m.cantidad,
               m.idalmacen, w.nombre AS warehouse_name, m.idturno,
               m.presentaciondestino
        FROM dbo.movsinv m
        LEFT JOIN dbo.conceptos c ON c.idconcepto = m.idconcepto
        LEFT JOIN dbo.insumos i ON i.idinsumo = m.idinsumo
        LEFT JOIN dbo.almacen w ON w.idalmacen = m.idalmacen
        {where}
        ORDER BY m.fecha DESC, m.movto DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses, parameters = _date_filters("m.fecha", from_date, to_date)
    if warehouse_id is not None:
        clauses.append("m.idalmacen = ?")
        parameters.append(warehouse_id)
    if item_id is not None:
        clauses.append("i.idinsumo = ?")
        parameters.append(item_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    from_sql = """
        FROM dbo.movtosalmacen m
        LEFT JOIN dbo.insumospresentaciones p
          ON p.idinsumospresentaciones = m.idinsumospresentaciones
        LEFT JOIN dbo.insumos i ON i.idinsumo = p.idinsumo
        LEFT JOIN dbo.conceptos c ON c.idconcepto = m.idconcepto
        LEFT JOIN dbo.almacen w ON w.idalmacen = m.idalmacen
    """
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total{from_sql}{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT m.fecha, m.movto AS movement_number, m.idcompra AS purchase_id,
               m.traspaso AS transfer_id, m.invfisico AS physical_count,
               m.idconcepto, c.descripcion AS concept_description,
               i.idinsumo, i.descripcion AS ingredient_description,
               m.idinsumospresentaciones AS presentation_id,
               p.descripcion AS presentation_description, m.costo, m.cantidad,
               m.idalmacen, w.nombre AS warehouse_name, m.idpedido AS order_id
        {from_sql}{where}
        ORDER BY m.fecha DESC, m.movto DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses: list[str] = []
    parameters: list[Any] = []
    if search is not None:
        clauses.append("(p.nombre LIKE ? OR p.razonsocial LIKE ? OR p.idproveedor LIKE ?)")
        pattern = f"%{search}%"
        parameters.extend((pattern, pattern, pattern))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.proveedores p{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT p.idproveedor, p.nombre, p.razonsocial, p.estatus
        FROM dbo.proveedores p{where}
        ORDER BY p.nombre, p.idproveedor
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses, parameters = _date_filters("h.fechaaplicacion", from_date, to_date)
    if supplier_id is not None:
        clauses.append("h.idproveedor = ?")
        parameters.append(supplier_id)
    if cancelled is not None:
        clauses.append("ISNULL(h.cancelado, 0) = ?")
        parameters.append(cancelled)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.compras h{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT h.idcompra, h.idempresa, h.folio, h.fechaaplicacion,
               h.idproveedor, p.nombre AS supplier_name, h.foliofactura,
               h.fechafactura, h.cancelado, h.subtotal, h.total
        FROM dbo.compras h
        LEFT JOIN dbo.proveedores p ON p.idproveedor = h.idproveedor
        {where}
        ORDER BY h.fechaaplicacion DESC, h.idcompra DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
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
    clauses, parameters = _date_filters("h.fechacaptura", from_date, to_date)
    if supplier_id is not None:
        clauses.append("h.idproveedor = ?")
        parameters.append(supplier_id)
    if cancelled is not None:
        clauses.append("ISNULL(h.cancelado, 0) = ?")
        parameters.append(cancelled)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.ordenescompra h{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT h.idordencompra, h.idempresa, h.folio, h.fechacaptura,
               h.fecharecepcion, h.idproveedor, p.nombre AS supplier_name,
               h.cancelado, h.aplicada, h.subtotal, h.total
        FROM dbo.ordenescompra h
        LEFT JOIN dbo.proveedores p ON p.idproveedor = h.idproveedor
        {where}
        ORDER BY h.fechacaptura DESC, h.idordencompra DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*parameters, offset, limit),
    )
    return _page_result(items, int(count_rows[0]["total"]), limit, offset)


@app.get(
    "/api/v1/purchases/orders/{order_id}",
    tags=["purchasing"],
    summary="Get a purchase order with ingredient lines",
)
def get_purchase_order(order_id: int) -> dict[str, Any]:
    """Return one purchase order and its ingredient/presentation lines."""
    headers = _fetch_rows(
        """
        SELECT h.idordencompra, h.idempresa, h.folio, h.fechacaptura,
               h.fecharecepcion, h.idproveedor, p.nombre AS supplier_name,
               h.cancelado, h.aplicada, h.subtotal, h.total
        FROM dbo.ordenescompra h
        LEFT JOIN dbo.proveedores p ON p.idproveedor = h.idproveedor
        WHERE h.idordencompra = ?
        """,
        (order_id,),
    )
    if not headers:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = _fetch_rows(
        """
        SELECT d.idinsumo, i.descripcion AS ingredient_description,
               d.idalmacen, w.nombre AS warehouse_name, d.costo, d.cantidad,
               d.descuento, d.impuesto1, d.impuesto1importe,
               d.impuesto2, d.impuesto2importe, d.impuesto3,
               d.impuesto3importe, d.importeconimpuestos
        FROM dbo.ordenescompramov d
        LEFT JOIN dbo.insumos i ON i.idinsumo = d.idinsumo
        LEFT JOIN dbo.almacen w ON w.idalmacen = d.idalmacen
        WHERE d.idordencompra = ?
        """,
        (order_id,),
    )
    return {"order": headers[0], "items": items}


@app.get(
    "/api/v1/purchases/{purchase_id}",
    tags=["purchasing"],
    summary="Get an applied purchase with ingredient lines",
)
def get_purchase(purchase_id: int) -> dict[str, Any]:
    """Return one applied purchase and its ingredient/warehouse lines."""
    headers = _fetch_rows(
        """
        SELECT h.idcompra, h.idempresa, h.folio, h.fechaaplicacion,
               h.idproveedor, p.nombre AS supplier_name, h.foliofactura,
               h.fechafactura, h.cancelado, h.subtotal, h.total
        FROM dbo.compras h
        LEFT JOIN dbo.proveedores p ON p.idproveedor = h.idproveedor
        WHERE h.idcompra = ?
        """,
        (purchase_id,),
    )
    if not headers:
        raise HTTPException(status_code=404, detail="Purchase not found")
    items = _fetch_rows(
        """
        SELECT d.idinsumo, i.descripcion AS ingredient_description,
               d.idalmacen, w.nombre AS warehouse_name, d.costo, d.cantidad,
               d.descuento, d.impuesto1, d.impuesto1importe,
               d.impuesto2, d.impuesto2importe, d.impuesto3,
               d.impuesto3importe, d.importesinimpuestos, d.importeconimpuestos
        FROM dbo.comprasmovtos d
        LEFT JOIN dbo.insumos i ON i.idinsumo = d.idinsumo
        LEFT JOIN dbo.almacen w ON w.idalmacen = d.idalmacen
        WHERE d.idcompra = ?
        """,
        (purchase_id,),
    )
    return {"purchase": headers[0], "items": items}
