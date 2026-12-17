from datetime import date
from decimal import Decimal
from io import BytesIO
from itertools import groupby
from typing import Any
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import PhysicalInventoryIngredientRow
from ..repositories.physical_inventory import PhysicalInventoryRepository

router = APIRouter()
repository = PhysicalInventoryRepository()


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


@router.get(
    "/inventory/physical-count",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def physical_inventory_page() -> HTMLResponse:
    """Provide a small warehouse selector for the physical-count workbook."""
    page = PHYSICAL_INVENTORY_PAGE.replace("__TODAY__", date.today().isoformat())
    return HTMLResponse(page)


@router.get(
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


@router.get(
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


@router.get(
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


@router.get(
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
) -> tuple[str, list[PhysicalInventoryIngredientRow]]:
    inventory = repository.get_inventory_data(
        warehouse_id, inventory_date, include_system_stock
    )
    if inventory is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    return inventory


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
