from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock

from openpyxl import load_workbook
from fastapi.testclient import TestClient
import pytest

from app import main


client = TestClient(main.app)


def test_health_is_public() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_data_routes_are_public(monkeypatch) -> None:
    monkeypatch.setattr(main, "_fetch_rows", lambda sql, parameters=(): [{"total": 0}])

    response = client.get("/api/v1/sales")

    assert response.status_code == 200
    assert response.json()["total"] == 0
    paths = client.get("/openapi.json").json()["paths"]
    assert all(
        "security" not in operation
        for path, methods in paths.items()
        if path.startswith("/api/v1/")
        for operation in methods.values()
    )


def test_sales_list_applies_date_and_status_filters(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "COUNT_BIG" in sql:
            return [{"total": 12}]
        return [{"folio": 5001, "total": "32.50"}]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/sales",
        params={
            "from_date": "2026-12-01",
            "to_date": "2026-12-02",
            "paid": "true",
            "cancelled": "false",
            "limit": 1,
            "offset": 3,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [{"folio": 5001, "total": "32.50"}],
        "total": 12,
        "limit": 1,
        "offset": 3,
        "has_more": True,
    }
    assert calls[0][1] == (
        date(2026, 12, 1),
        date(2026, 12, 2),
        True,
        False,
    )
    assert calls[1][1] == (*calls[0][1], 3, 1)


def test_invalid_date_range_is_rejected_before_database_access(monkeypatch) -> None:
    database = Mock(side_effect=AssertionError("database must not be accessed"))
    monkeypatch.setattr(main, "database_connection", database)

    response = client.get(
        "/api/v1/sales",
        params={"from_date": "2026-12-03", "to_date": "2026-12-02"},
    )

    assert response.status_code == 422
    database.assert_not_called()


def test_sale_detail_returns_header_items_and_payments(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "FROM dbo.cheques h" in sql:
            return [{"folio": 123, "total": "50.00"}]
        if "FROM dbo.cheqdet d" in sql:
            return [{"idproducto": "P1", "quantity": "2"}]
        if "FROM dbo.chequespagos p" in sql:
            return [{"payment_method": "Cash", "importe": "50.00"}]
        raise AssertionError(f"Unexpected query: {sql}")

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/sales/123")

    assert response.status_code == 200
    assert response.json() == {
        "sale": {"folio": 123, "total": "50.00"},
        "items": [{"idproducto": "P1", "quantity": "2"}],
        "payments": [{"payment_method": "Cash", "importe": "50.00"}],
    }
    assert [call[1] for call in calls] == [(123,), (123,), (123,)]


def test_missing_sale_returns_404_without_loading_children(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append(sql)
        return []

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/sales/999999")

    assert response.status_code == 404
    assert len(calls) == 1


def test_product_filter_uses_fixed_channel_column(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [{"total": 0}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/catalog/products",
        params={"available_for": "delivery", "group_id": "G1"},
    )

    assert response.status_code == 200
    assert "ISNULL(p.usardomicilio, 0) = 1" in calls[0][0]
    assert calls[0][1] == ("G1",)
    assert calls[1][1] == ("G1", 0, 100)


def test_ingredients_endpoint_lists_catalog_without_requiring_stock(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "COUNT_BIG" in sql:
            return [{"total": 680}]
        return [
            {
                "idinsumo": "I01",
                "descripcion": "Coffee",
                "unidad": "KG",
                "elaborado": False,
            }
        ]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/ingredients",
        params={"search": "coffee", "limit": 1, "offset": 4},
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "idinsumo": "I01",
                "descripcion": "Coffee",
                "unidad": "KG",
                "elaborado": False,
            }
        ],
        "total": 680,
        "limit": 1,
        "offset": 4,
        "has_more": True,
    }
    assert "FROM dbo.insumos i" in calls[0][0]
    assert "acumuladoinsumos" not in calls[0][0]
    assert calls[0][1] == ("%coffee%", "%coffee%")
    assert calls[1][1] == ("%coffee%", "%coffee%", 4, 1)


def test_ingredient_groups_endpoint_lists_all_groups(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [
            {"idgruposi": "003", "descripcion": "ABARROTES"},
            {"idgruposi": "004", "descripcion": "CARNES"},
        ]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/inventory/groups")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {"idgruposi": "003", "descripcion": "ABARROTES"},
            {"idgruposi": "004", "descripcion": "CARNES"},
        ],
        "count": 2,
    }
    assert "FROM dbo.gruposi" in calls[0][0]
    assert "ORDER BY descripcion, idgruposi" in calls[0][0]
    assert calls[0][1] == ()


def test_presentations_endpoint_returns_ingredient_and_unit_fields(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "COUNT_BIG" in sql:
            return [{"total": 622}]
        return [
            {
                "idinsumospresentaciones": "P01",
                "descripcion": "Coffee bag",
                "idinsumo": "I01",
                "ingredient_description": "Coffee",
                "unidad": "KG",
                "rendimiento": "1.0000",
            }
        ]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/presentations",
        params={"item_id": "I01", "search": "bag", "limit": 1},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 622
    assert response.json()["items"][0]["idinsumospresentaciones"] == "P01"
    assert response.json()["items"][0]["ingredient_description"] == "Coffee"
    assert "dbo.insumospresentaciones" in calls[0][0]
    assert "LEFT JOIN dbo.insumos" in calls[1][0]
    assert calls[0][1] == ("%bag%", "%bag%", "I01")
    assert calls[1][1] == ("%bag%", "%bag%", "I01", 0, 1)


def test_physical_inventory_download_includes_only_warehouse_movements(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "FROM dbo.almacen" in sql:
            return [{"idalmacen": "3", "nombre": "COCINA"}]
        return [
            {
                "idinsumo": "00301",
                "descripcion": "ACEITE",
                "idgruposi": "003",
                "group_name": "ABARROTES",
                "unidad": "LTS",
            },
            {
                "idinsumo": "00402",
                "descripcion": "SAL",
                "idgruposi": "004",
                "group_name": "CARNES",
                "unidad": "KGS",
            },
        ]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/physical-count.xlsx",
        params={"warehouse_id": "3", "inventory_date": "2026-12-09"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert calls[0][1] == ("3",)
    assert "FROM dbo.movsinv m" in calls[1][0]
    assert "FROM dbo.movtosalmacen m" in calls[1][0]
    assert "FROM dbo.invfisico h" in calls[1][0]
    assert "ISNULL(h.cancelado, 0) = 0" in calls[1][0]
    assert "h.idalmacen1 = ? OR h.idalmacen2 = ?" in calls[1][0]
    assert "li.last_inventory_date IS NULL" in calls[1][0]
    assert "m.fecha > li.last_inventory_date" in calls[1][0]
    assert "d.inventariable = 1" in calls[1][0]
    assert (
        "LEFT JOIN dbo.gruposi g ON g.idgruposi = i.idgruposi"
        in calls[1][0]
    )
    assert (
        "ORDER BY group_name, i.idgruposi, i.descripcion, i.idinsumo"
        in calls[1][0]
    )
    assert "h.fecha < DATEADD(day, 1, ?)" in calls[1][0]
    assert calls[1][0].count("m.fecha < DATEADD(day, 1, ?)") == 2
    assert calls[1][1] == (
        "3",
        "3",
        date(2026, 12, 9),
        "3",
        date(2026, 12, 9),
        "3",
        date(2026, 12, 9),
    )

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    sheet = workbook["Inventario físico"]
    values = list(sheet.values)
    assert values[0][0] == "INVENTARIO FÍSICO"
    assert values[1][0] == "INVENTARIO AL 09/12/2026   ALMACÉN: 3 (COCINA)"
    assert values[3][0] == "GRUPO: 003 ABARROTES"
    assert values[4] == ("CLAVE", "DESCRIPCIÓN", "EXISTENCIA", "UNIDAD")
    assert values[5] == ("00301", "ACEITE", None, "LTS")
    assert values[6][0] == "GRUPO: 004 CARNES"
    assert values[8] == ("00402", "SAL", None, "KGS")


def test_development_physical_inventory_includes_system_balance(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "FROM dbo.almacen" in sql:
            return [{"idalmacen": "3", "nombre": "COCINA"}]
        return [
            {
                "idinsumo": "00301",
                "descripcion": "ACEITE",
                "idgruposi": "003",
                "group_name": "ABARROTES",
                "unidad": "LTS",
                "system_stock": "12.5000",
            }
        ]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/physical-count-dev.xlsx",
        params={"warehouse_id": "3", "inventory_date": "2026-12-09"},
    )

    assert response.status_code == 200
    assert calls[1][1] == (
        "3",
        "3",
        date(2026, 12, 9),
        "3",
        date(2026, 12, 9),
        "3",
        date(2026, 12, 9),
        "3",
    )
    assert "d.inventariable = 1" in calls[1][0]
    assert "dbo.acumuladoinsumos a" in calls[1][0]
    assert "a.idalmacen = ?" in calls[1][0]

    sheet = load_workbook(BytesIO(response.content), data_only=True).active
    values = list(sheet.values)
    assert values[0][0] == "INVENTARIO FÍSICO - DEV"
    assert values[4] == (
        "CLAVE",
        "DESCRIPCIÓN",
        "EXISTENCIA",
        "EXISTENCIA SISTEMA (DEV)",
        "UNIDAD",
    )
    assert values[5] == ("00301", "ACEITE", None, 12.5, "LTS")


def test_physical_inventory_download_rejects_unknown_warehouse(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        main,
        "_fetch_rows",
        lambda sql, parameters=(): calls.append((sql, parameters)) or [],
    )

    response = client.get(
        "/api/v1/inventory/physical-count.xlsx",
        params={"warehouse_id": "missing"},
    )

    assert response.status_code == 404
    assert calls == [
        (
            "SELECT idalmacen, nombre FROM dbo.almacen WHERE idalmacen = ?",
            ("missing",),
        )
    ]


def test_physical_inventory_page_is_available() -> None:
    response = client.get("/inventory/physical-count")

    assert response.status_code == 200
    assert 'id="warehouse"' in response.text
    assert '"physical-count.xlsx"' in response.text
    assert '"physical-count-dev.xlsx"' in response.text
    assert '"physical-count.pdf"' in response.text
    assert '"physical-count-dev.pdf"' in response.text
    assert "__TODAY__" not in response.text


def test_dashboard_and_static_assets_are_available() -> None:
    dashboard = client.get("/dashboard")
    stylesheet = client.get("/static/dashboard.css")
    script = client.get("/static/dashboard.js")

    assert dashboard.status_code == 200
    assert dashboard.headers["content-type"].startswith("text/html")
    assert "Resumen" in dashboard.text
    assert 'id="sales-chart"' in dashboard.text
    assert stylesheet.status_code == 200
    assert "stats-grid" in stylesheet.text
    assert script.status_code == 200
    assert "/api/v1/sales/summary" in script.text


def test_physical_inventory_pdf_downloads_standard_and_dev_variants(
    monkeypatch,
) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "FROM dbo.almacen" in sql:
            return [{"idalmacen": "3", "nombre": "COCINA"}]
        item = {
            "idinsumo": "00301",
            "descripcion": "ACEITE",
            "idgruposi": "003",
            "group_name": "ABARROTES",
            "unidad": "LTS",
        }
        if "dbo.acumuladoinsumos" in sql:
            item["system_stock"] = "12.5000"
        return [item]

    monkeypatch.setattr(main, "_fetch_rows", fake_fetch_rows)
    for path, is_dev in (
        ("/api/v1/inventory/physical-count.pdf", False),
        ("/api/v1/inventory/physical-count-dev.pdf", True),
    ):
        response = client.get(
            path,
            params={"warehouse_id": "3", "inventory_date": "2026-12-09"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF-")
        assert (
            "inventario_fisico_dev" in response.headers["content-disposition"]
        ) is is_dev
        query, parameters = calls[-1]
        assert "d.inventariable = 1" in query
        assert parameters == (
            (
                "3",
                "3",
                date(2026, 12, 9),
                "3",
                date(2026, 12, 9),
                "3",
                date(2026, 12, 9),
                "3",
            )
            if is_dev
            else (
                "3",
                "3",
                date(2026, 12, 9),
                "3",
                date(2026, 12, 9),
                "3",
                date(2026, 12, 9),
            )
        )
        assert ("dbo.acumuladoinsumos" in query) is is_dev


def test_connection_string_quotes_values_and_enables_encryption(monkeypatch) -> None:
    for key, value in {
        "DB_SERVER": r"localhost\SQLEXPRESS",
        "DB_NAME": "softrestaurant12",
        "DB_USER": "readonly",
        "DB_PASSWORD": "pass};word",
    }.items():
        monkeypatch.setenv(key, value)

    connection_string = main._connection_string()
    assert "PWD={pass}};word};" in connection_string
    assert "Encrypt=yes;TrustServerCertificate=yes;" in connection_string


def test_json_value_preserves_decimal_precision() -> None:
    assert main._json_value(Decimal("12.300")) == "12.300"
