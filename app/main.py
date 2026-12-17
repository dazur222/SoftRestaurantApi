<<<<<<< HEAD
from fastapi import FastAPI

from .routers import (
    catalog,
    incoming_posts,
    inventory,
    physical_inventory,
    purchasing,
    sales,
    service,
)
=======
import base64
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO
from itertools import groupby
from pathlib import Path
from typing import Any, Iterator, Literal
from uuid import UUID
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import pyodbc
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
>>>>>>> afab0168220016798d38e501b7e55294b6f0ee1e

app = FastAPI(
    title="SoftRestaurant Read-Only API",
    description=(
        "Read-only sales, catalog, inventory, and purchasing endpoints for "
        "SoftRestaurant. Endpoints are publicly accessible."
    ),
    version="1.0.0",
)
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)

<<<<<<< HEAD
app.include_router(service.router)
app.include_router(incoming_posts.router)
app.include_router(sales.router)
app.include_router(catalog.router)
app.include_router(inventory.router)
app.include_router(physical_inventory.router)
app.include_router(purchasing.router)
=======
PHYSICAL_INVENTORY_PAGE = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Inventario físico</title>
  <style>
    body { font: 16px system-ui, sans-serif; margin: 3rem auto; max-width: 38rem; padding: 0 1rem; color: #172b4d; }
    main { border: 1px solid #d5dce5; border-radius: 10px; padding: 2rem; }
    label { display: block; font-weight: 600; margin: 1.25rem 0 .4rem; }
    select, input, button { box-sizing: border-box; font: inherit; padding: .65rem; width: 100%; }
    button { background: #174a7e; border: 0; border-radius: 5px; color: white; cursor: pointer; margin-top: 1.5rem; }
    button:disabled { cursor: wait; opacity: .6; }
    #message { min-height: 1.5rem; }
  </style>
</head>
<body>
  <main>
    <h1>Inventario físico</h1>
    <p>Genera una hoja de conteo con los insumos que tienen movimientos en el almacén seleccionado.</p>
    <form id="inventory-form">
      <label for="warehouse">Almacén</label>
      <select id="warehouse" name="warehouse_id" required disabled>
        <option value="">Cargando almacenes…</option>
      </select>
      <label for="inventory-date">Fecha del inventario</label>
      <input id="inventory-date" name="inventory_date" type="date" value="__TODAY__" required>
      <button id="generate" type="submit" value="standard" disabled>Descargar formato Excel</button>
      <button id="generate-dev" type="submit" value="dev" disabled>
        Descargar DEV (incluye existencia del sistema)
      </button>
      <button id="generate-pdf" type="submit" value="standard-pdf" disabled>
        Descargar formato PDF
      </button>
      <button id="generate-dev-pdf" type="submit" value="dev-pdf" disabled>
        Descargar DEV en PDF
      </button>
      <p id="message" role="status" aria-live="polite"></p>
    </form>
  </main>
  <script>
    const warehouse = document.getElementById("warehouse");
    const buttons = [
      document.getElementById("generate"),
      document.getElementById("generate-dev"),
      document.getElementById("generate-pdf"),
      document.getElementById("generate-dev-pdf")
    ];
    const message = document.getElementById("message");

    fetch("/api/v1/inventory/warehouses")
      .then(async response => {
        if (!response.ok) throw new Error("No fue posible cargar los almacenes.");
        return response.json();
      })
      .then(data => {
        warehouse.replaceChildren(new Option("Selecciona un almacén", ""));
        for (const item of data.items) {
          warehouse.add(new Option(`${item.nombre} (${item.idalmacen})`, item.idalmacen));
        }
        warehouse.disabled = false;
        for (const button of buttons) button.disabled = false;
        if (!data.items.length) message.textContent = "No hay almacenes disponibles.";
      })
      .catch(error => { message.textContent = error.message; });

    document.getElementById("inventory-form").addEventListener("submit", event => {
      event.preventDefault();
      if (!warehouse.value) {
        message.textContent = "Selecciona un almacén.";
        return;
      }
      const params = new URLSearchParams({
        warehouse_id: warehouse.value,
        inventory_date: document.getElementById("inventory-date").value
      });
      const endpoints = {
        "standard": "physical-count.xlsx",
        "dev": "physical-count-dev.xlsx",
        "standard-pdf": "physical-count.pdf",
        "dev-pdf": "physical-count-dev.pdf"
      };
      const endpoint = endpoints[event.submitter?.value ?? "standard"];
      window.location.assign(`/api/v1/inventory/${endpoint}?${params}`);
    });
  </script>
</body>
</html>
"""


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


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def dashboard_page() -> FileResponse:
    """Serve the browser dashboard for sales, inventory, and reports."""
    return FileResponse(Path(__file__).parent / "static" / "dashboard.html")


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
    "/inventory/physical-count",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def physical_inventory_page() -> HTMLResponse:
    """Provide a small warehouse selector for the physical-count workbook."""
    page = PHYSICAL_INVENTORY_PAGE.replace("__TODAY__", date.today().isoformat())
    return HTMLResponse(page)


@app.get(
    "/api/v1/inventory/physical-count.xlsx",
    tags=["inventory"],
    summary="Download a physical count sheet for post-inventory movements",
)
def download_physical_inventory(
    warehouse_id: str = Query(min_length=1, max_length=50),
    inventory_date: date | None = None,
) -> StreamingResponse:
    """Build a blind paper count sheet for one warehouse."""
    return _physical_inventory_excel_response(warehouse_id, inventory_date, False)


@app.get(
    "/api/v1/inventory/physical-count-dev.xlsx",
    tags=["inventory"],
    summary="Download a development count sheet for post-inventory movements",
)
def download_development_physical_inventory(
    warehouse_id: str = Query(min_length=1, max_length=50),
    inventory_date: date | None = None,
) -> StreamingResponse:
    """Build a development count sheet that also shows the system balance."""
    return _physical_inventory_excel_response(warehouse_id, inventory_date, True)


@app.get(
    "/api/v1/inventory/physical-count.pdf",
    tags=["inventory"],
    summary="Download a PDF count sheet for post-inventory movements",
)
def download_physical_inventory_pdf(
    warehouse_id: str = Query(min_length=1, max_length=50),
    inventory_date: date | None = None,
) -> StreamingResponse:
    """Build a blind PDF count sheet for one warehouse."""
    return _physical_inventory_pdf_response(warehouse_id, inventory_date, False)


@app.get(
    "/api/v1/inventory/physical-count-dev.pdf",
    tags=["inventory"],
    summary="Download a development PDF count sheet for post-inventory movements",
)
def download_development_physical_inventory_pdf(
    warehouse_id: str = Query(min_length=1, max_length=50),
    inventory_date: date | None = None,
) -> StreamingResponse:
    """Build a development PDF count sheet that shows the system balance."""
    return _physical_inventory_pdf_response(warehouse_id, inventory_date, True)


def _physical_inventory_data(
    warehouse_id: str,
    inventory_date: date,
    include_system_stock: bool,
) -> tuple[str, list[dict[str, Any]]]:
    warehouses = _fetch_rows(
        "SELECT idalmacen, nombre FROM dbo.almacen WHERE idalmacen = ?",
        (warehouse_id,),
    )
    if not warehouses:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    warehouse_name = str(warehouses[0]["nombre"])

    system_stock_select = (
        ", COALESCE(a.existencia, 0) AS system_stock" if include_system_stock else ""
    )
    system_stock_join = (
        """
        LEFT JOIN dbo.acumuladoinsumos a
          ON a.idinsumo = i.idinsumo AND a.idalmacen = ?
        """
        if include_system_stock
        else ""
    )
    parameters = (
        (
            warehouse_id,
            warehouse_id,
            inventory_date,
            warehouse_id,
            inventory_date,
            warehouse_id,
            inventory_date,
            warehouse_id,
        )
        if include_system_stock
        else (
            warehouse_id,
            warehouse_id,
            inventory_date,
            warehouse_id,
            inventory_date,
            warehouse_id,
            inventory_date,
        )
    )
    ingredients = _fetch_rows(
        f"""
        WITH last_inventory AS (
            SELECT MAX(h.fecha) AS last_inventory_date
            FROM dbo.invfisico h
            WHERE ISNULL(h.cancelado, 0) = 0
              AND (h.idalmacen1 = ? OR h.idalmacen2 = ?)
              AND h.fecha < DATEADD(day, 1, ?)
        ),
        moved_ingredients AS (
            SELECT m.idinsumo
            FROM dbo.movsinv m
            CROSS JOIN last_inventory li
            WHERE m.idalmacen = ?
              AND (
                  li.last_inventory_date IS NULL
                  OR m.fecha > li.last_inventory_date
              )
              AND m.fecha < DATEADD(day, 1, ?)
            UNION
            SELECT p.idinsumo
            FROM dbo.movtosalmacen m
            INNER JOIN dbo.insumospresentaciones p
              ON p.idinsumospresentaciones = m.idinsumospresentaciones
            CROSS JOIN last_inventory li
            WHERE m.idalmacen = ?
              AND (
                  li.last_inventory_date IS NULL
                  OR m.fecha > li.last_inventory_date
              )
              AND m.fecha < DATEADD(day, 1, ?)
        )
        SELECT i.idinsumo, i.descripcion, i.idgruposi,
               COALESCE(g.descripcion, N'SIN GRUPO') AS group_name, i.unidad
               {system_stock_select}
        FROM moved_ingredients m
        INNER JOIN dbo.insumos i ON i.idinsumo = m.idinsumo
        INNER JOIN dbo.insumosdetalle d
          ON d.idinsumo = i.idinsumo AND d.inventariable = 1
        LEFT JOIN dbo.gruposi g ON g.idgruposi = i.idgruposi
        {system_stock_join}
        ORDER BY group_name, i.idgruposi, i.descripcion, i.idinsumo
        """,
        parameters,
    )
    return warehouse_name, ingredients


def _physical_inventory_excel_response(
    warehouse_id: str,
    inventory_date: date | None,
    include_system_stock: bool,
) -> StreamingResponse:
    report_date = inventory_date or date.today()
    warehouse_name, ingredients = _physical_inventory_data(
        warehouse_id, report_date, include_system_stock
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Inventario físico DEV" if include_system_stock else "Inventario físico"
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "A5"
    headers = ["CLAVE", "DESCRIPCIÓN", "EXISTENCIA"]
    if include_system_stock:
        headers.append("EXISTENCIA SISTEMA (DEV)")
    headers.append("UNIDAD")
    column_count = len(headers)
    widths = (16, 48, 22, 24, 14)
    for column, width in zip(("A", "B", "C", "D", "E")[:column_count], widths):
        sheet.column_dimensions[column].width = width
    sheet.merge_cells(
        start_row=1, start_column=1, end_row=1, end_column=column_count
    )
    sheet["A1"] = (
        "INVENTARIO FÍSICO - DEV"
        if include_system_stock
        else "INVENTARIO FÍSICO"
    )
    sheet["A1"].font = Font(bold=True, size=16, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor="174A7E")
    sheet["A1"].alignment = Alignment(horizontal="center")
    sheet.row_dimensions[1].height = 30
    sheet.merge_cells(
        start_row=2, start_column=1, end_row=2, end_column=column_count
    )
    sheet["A2"] = (
        f"INVENTARIO AL {report_date.strftime('%d/%m/%Y')}   "
        f"ALMACÉN: {warehouse_id} ({warehouse_name})"
    )
    sheet["A2"].font = Font(bold=True, size=11)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin_gray = Side(style="thin", color="A6A6A6")
    cell_border = Border(
        left=thin_gray, right=thin_gray, top=thin_gray, bottom=thin_gray
    )
    row_number = 4
    current_group: tuple[str, str] | None = None
    for ingredient in ingredients:
        group_id = (
            str(ingredient["idgruposi"])
            if ingredient["idgruposi"] is not None
            else ""
        )
        group_name = str(ingredient["group_name"])
        group_key = (group_name, group_id)
        if group_key != current_group:
            current_group = group_key
            sheet.merge_cells(
                start_row=row_number,
                start_column=1,
                end_row=row_number,
                end_column=column_count,
            )
            group_label = (
                f"GRUPO: {group_id} {group_name}" if group_id else "GRUPO: SIN GRUPO"
            )
            group_cell = sheet.cell(row=row_number, column=1, value=group_label)
            group_cell.font = Font(bold=True, color="174A7E")
            group_cell.fill = PatternFill("solid", fgColor="EAF1F8")
            row_number += 1
            for column, header in enumerate(headers, start=1):
                cell = sheet.cell(row=row_number, column=column, value=header)
                cell.font = Font(bold=True)
                cell.fill = header_fill
                cell.border = cell_border
                cell.alignment = Alignment(horizontal="center")
            row_number += 1

        values = [str(ingredient["idinsumo"]), ingredient["descripcion"], None]
        if include_system_stock:
            values.append(Decimal(str(ingredient["system_stock"])))
        values.append(ingredient["unidad"])
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_number, column=column, value=value)
            cell.border = cell_border
            if column != 2:
                cell.alignment = Alignment(horizontal="center")
        row_number += 1

    if not ingredients:
        sheet.merge_cells(
            start_row=row_number,
            start_column=1,
            end_row=row_number,
            end_column=column_count,
        )
        sheet.cell(
            row=row_number,
            column=1,
            value="SIN INSUMOS CON MOVIMIENTOS EN ESTE ALMACÉN",
        ).font = Font(italic=True, color="666666")

    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.orientation = "portrait"
    sheet.print_title_rows = "1:2"

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                'attachment; filename="inventario_fisico'
                f'{"_dev" if include_system_stock else ""}_'
                f'{report_date.isoformat()}.xlsx"'
            )
        },
    )


def _physical_inventory_pdf_response(
    warehouse_id: str,
    inventory_date: date | None,
    include_system_stock: bool,
) -> StreamingResponse:
    report_date = inventory_date or date.today()
    warehouse_name, ingredients = _physical_inventory_data(
        warehouse_id, report_date, include_system_stock
    )
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        leftMargin=24,
        rightMargin=24,
        topMargin=55,
        bottomMargin=30,
    )
    base_style = getSampleStyleSheet()["BodyText"]
    cell_style = ParagraphStyle(
        "InventoryCell",
        parent=base_style,
        fontName="Helvetica",
        fontSize=8,
        leading=10,
    )
    number_style = ParagraphStyle(
        "InventoryNumber",
        parent=cell_style,
        alignment=2,
    )
    header_style = ParagraphStyle(
        "InventoryHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        alignment=1,
        textColor=colors.HexColor("#174A7E"),
    )
    group_style = ParagraphStyle(
        "InventoryGroup",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#174A7E"),
    )
    column_headers = ["CLAVE", "DESCRIPCIÓN", "EXISTENCIA"]
    if include_system_stock:
        column_headers.append("EXISTENCIA SISTEMA (DEV)")
    column_headers.append("UNIDAD")
    column_widths = (
        [58, 200, 85, 135, 62]
        if include_system_stock
        else [65, 290, 125, 60]
    )
    story: list[Any] = []
    if ingredients:
        for (group_name, group_id), group_items in groupby(
            ingredients,
            key=lambda item: (
                str(item["group_name"]),
                str(item["idgruposi"]) if item["idgruposi"] is not None else "",
            ),
        ):
            group_label = (
                f"GRUPO: {group_id} {group_name}"
                if group_id
                else "GRUPO: SIN GRUPO"
            )
            table_rows = [
                [Paragraph(escape(group_label), group_style)]
                + [""] * (len(column_headers) - 1),
                [
                    Paragraph(escape(header), header_style)
                    for header in column_headers
                ],
            ]
            for ingredient in group_items:
                row = [
                    Paragraph(escape(str(ingredient["idinsumo"])), cell_style),
                    Paragraph(escape(str(ingredient["descripcion"] or "")), cell_style),
                    "",
                ]
                if include_system_stock:
                    row.append(
                        Paragraph(
                            escape(str(ingredient["system_stock"])),
                            number_style,
                        )
                    )
                row.append(
                    Paragraph(escape(str(ingredient["unidad"] or "")), cell_style)
                )
                table_rows.append(row)

            table = Table(
                table_rows,
                colWidths=column_widths,
                repeatRows=2,
                hAlign="LEFT",
            )
            table.setStyle(
                TableStyle(
                    [
                        ("SPAN", (0, 0), (-1, 0)),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF1F8")),
                        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#D9EAF7")),
                        ("GRID", (0, 1), (-1, -1), 0.25, colors.HexColor("#A6A6A6")),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("ALIGN", (2, 1), (2, -1), "CENTER"),
                        ("ALIGN", (-1, 1), (-1, -1), "CENTER"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.extend((table, Spacer(1, 8)))
    else:
        story.append(
            Paragraph(
                "SIN INSUMOS CON MOVIMIENTOS EN ESTE ALMACÉN",
                cell_style,
            )
        )

    report_title = (
        "INVENTARIO FÍSICO - DEV"
        if include_system_stock
        else "INVENTARIO FÍSICO"
    )
    formatted_report_date = report_date.strftime("%d/%m/%Y")

    def draw_page(canvas: Any, page_document: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 12)
        canvas.setFillColor(colors.HexColor("#174A7E"))
        canvas.drawString(document.leftMargin, letter[1] - 30, report_title)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.black)
        canvas.drawString(
            document.leftMargin,
            letter[1] - 43,
            f"INVENTARIO AL {formatted_report_date}   ALMACÉN: {warehouse_id} ({warehouse_name})",
        )
        canvas.drawRightString(
            letter[0] - document.rightMargin,
            16,
            f"Página {page_document.page}",
        )
        canvas.restoreState()

    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    output.seek(0)
    suffix = "_dev" if include_system_stock else ""
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="inventario_fisico{suffix}_'
                f'{report_date.isoformat()}.pdf"'
            )
        },
    )


@app.get(
    "/api/v1/inventory/groups",
    tags=["inventory"],
    summary="List ingredient groups",
)
def list_ingredient_groups() -> dict[str, Any]:
    """Return all ingredient-group identifiers and descriptions."""
    items = _fetch_rows(
        """
        SELECT idgruposi, descripcion
        FROM dbo.gruposi
        ORDER BY descripcion, idgruposi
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
    clauses: list[str] = []
    parameters: list[Any] = []
    if search is not None:
        clauses.append("(p.idinsumospresentaciones LIKE ? OR p.descripcion LIKE ?)")
        pattern = f"%{search}%"
        parameters.extend((pattern, pattern))
    if item_id is not None:
        clauses.append("p.idinsumo = ?")
        parameters.append(item_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    count_rows = _fetch_rows(
        f"SELECT COUNT_BIG(*) AS total FROM dbo.insumospresentaciones p{where}",
        tuple(parameters),
    )
    items = _fetch_rows(
        f"""
        SELECT p.idinsumospresentaciones, p.descripcion,
               p.idinsumo, i.descripcion AS ingredient_description,
               p.idgruposi, p.rendimiento, p.unidad
        FROM dbo.insumospresentaciones p
        LEFT JOIN dbo.insumos i ON i.idinsumo = p.idinsumo
        {where}
        ORDER BY p.descripcion, p.idinsumospresentaciones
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
>>>>>>> afab0168220016798d38e501b7e55294b6f0ee1e
