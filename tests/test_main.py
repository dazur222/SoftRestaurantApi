import asyncio
import json
from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock

from openpyxl import load_workbook
from fastapi.testclient import TestClient
import pytest

from app import database as db, main
from app.routers import incoming_posts


client = TestClient(main.app)


def test_health_is_public() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_data_routes_are_public(monkeypatch) -> None:
    monkeypatch.setattr(
        db, "_fetch_rows", lambda sql, parameters=(): [{"total": 0}]
    )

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


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/sales/summary",
        "/api/v1/sales/products",
        "/api/v1/catalog/groups",
        "/api/v1/reference/payment-methods",
        "/api/v1/inventory/warehouses",
        "/api/v1/inventory/stock",
        "/api/v1/inventory/stock/ingredients",
        "/api/v1/inventory/stock/ingredients/I01/warehouses",
        "/api/v1/inventory/stock-targets",
        "/api/v1/inventory/movements",
        "/api/v1/inventory/warehouse-movements",
        "/api/v1/suppliers",
        "/api/v1/purchases",
        "/api/v1/purchases/orders",
    ],
)
def test_repository_backed_list_routes_return_empty_results(path, monkeypatch) -> None:
    monkeypatch.setattr(
        db,
        "_fetch_rows",
        lambda sql, parameters=(): (
            [{"total": 0}] if "COUNT_BIG(*) AS total" in sql else []
        ),
    )

    response = client.get(path)

    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.parametrize(
    "path",
    ["/api/v1/purchases/1", "/api/v1/purchases/orders/1"],
)
def test_missing_purchase_records_return_404(path, monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append(sql)
        return []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)

    response = client.get(path)

    assert response.status_code == 404
    assert len(calls) == 1


def test_sales_list_applies_date_and_status_filters(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "COUNT_BIG" in sql:
            return [{"total": 12}]
        return [{"folio": 5001, "total": "32.50"}]

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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


def test_sales_list_supports_total_ordering(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [{"total": 0}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/sales",
        params={"order_by": "total", "direction": "asc"},
    )

    assert response.status_code == 200
    assert "ORDER BY h.total ASC, h.folio DESC" in calls[1][0]
    assert calls[1][1] == (0, 100)


def test_sales_list_rejects_unsupported_ordering(monkeypatch) -> None:
    database = Mock(side_effect=AssertionError("database must not be accessed"))
    monkeypatch.setattr(db, "database_connection", database)

    response = client.get("/api/v1/sales?order_by=unknown")

    assert response.status_code == 422
    database.assert_not_called()


def test_sales_products_rank_non_cancelled_items_and_filter_dates(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [
            {
                "product_id": "P1",
                "product_description": "Tacos",
                "quantity_sold": "12",
                "sales_total": "840.00",
            }
        ]

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/sales/products",
        params={
            "from_date": "2026-12-01",
            "to_date": "2026-12-02",
            "order_by": "revenue",
            "limit": 5,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "product_id": "P1",
                "product_description": "Tacos",
                "quantity_sold": "12",
                "sales_total": "840.00",
            }
        ],
        "count": 1,
    }
    sql, parameters = calls[0]
    assert "ISNULL(h.cancelado, 0) = 0" in sql
    assert "SUM(ISNULL(d.cantidad, 0)) AS quantity_sold" in sql
    assert "SUM(ISNULL(d.cantidad, 0) * ISNULL(d.precio, 0)) AS sales_total" in sql
    assert "ORDER BY sales_total DESC" in sql
    assert parameters == (5, date(2026, 12, 1), date(2026, 12, 2))


def test_sales_products_default_order_has_unique_columns(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/sales/products")

    assert response.status_code == 200
    sql = " ".join(calls[0][0].split())
    assert "ORDER BY quantity_sold DESC, sales_total DESC" in sql
    assert "ORDER BY quantity_sold DESC, quantity_sold DESC" not in sql


def test_sales_products_can_rank_least_sold_first(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/sales/products?direction=asc")

    assert response.status_code == 200
    sql = " ".join(calls[0][0].split())
    assert "HAVING SUM(ISNULL(d.cantidad, 0)) > 0" in sql
    assert "ORDER BY quantity_sold ASC, sales_total ASC" in sql


def test_invalid_date_range_is_rejected_before_database_access(monkeypatch) -> None:
    database = Mock(side_effect=AssertionError("database must not be accessed"))
    monkeypatch.setattr(db, "database_connection", database)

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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/sales/999999")

    assert response.status_code == 404
    assert len(calls) == 1


def test_product_filter_uses_fixed_channel_column(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [{"total": 0}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/catalog/products",
        params={"available_for": "delivery", "group_id": "G1"},
    )

    assert response.status_code == 200
    assert "ISNULL(p.usardomicilio, 0) = 1" in calls[0][0]
    assert "dbo.ProductViewSRX suspended_product" in calls[0][0]
    assert "suspended_product.IsBlockedInSr = 1" in calls[0][0]
    assert "disabled_group.idgrupo = p.idgrupo" in calls[0][0]
    assert "IN ('DESHABILITADOS', 'SUSPENDIDOS')" in calls[0][0]
    assert calls[0][1] == ("G1",)
    assert calls[1][1] == ("G1", 0, 100)


def test_product_filter_can_include_suspended_products(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append(sql)
        return [{"total": 0}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/catalog/products",
        params={"include_suspended": "true"},
    )

    assert response.status_code == 200
    assert all("dbo.ProductViewSRX suspended_product" not in sql for sql in calls)


def test_catalog_products_include_recipe_and_price_cost_ratio(monkeypatch) -> None:
    def fake_fetch_rows(sql, parameters=()):
        if "COUNT_BIG(*) AS total" in sql:
            return [{"total": 1}]
        if "FROM dbo.productos p" in sql:
            return [
                {
                    "idproducto": "P1",
                    "descripcion": "Pasta",
                    "product_price": "90.00",
                }
            ]
        if "FROM dbo.costos c" in sql:
            return [
                {
                    "idproducto": "P1",
                    "ingredient_description": "Pasta",
                    "cantidad": "2",
                    "unidad": "KG",
                    "ingredient_unit_cost": "10.00",
                },
                {
                    "idproducto": "P1",
                    "ingredient_description": "Salsa",
                    "cantidad": "1",
                    "unidad": "L",
                    "ingredient_unit_cost": "5.00",
                },
            ]
        raise AssertionError(f"Unexpected query: {sql}")

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/catalog/products?include_suspended=true")

    assert response.status_code == 200
    product = response.json()["items"][0]
    assert product["receta"] == "2 KG Pasta, 1 L Salsa"
    assert product["receta_detalle"] == [
        {
            "insumo": "Pasta",
            "cantidad": "2",
            "unidad": "KG",
            "costo_unitario": "10.00",
            "costo_total": "20.00",
        },
        {
            "insumo": "Salsa",
            "cantidad": "1",
            "unidad": "L",
            "costo_unitario": "5.00",
            "costo_total": "5.00",
        },
    ]
    assert product["price_cost_ratio"] == "3.6"
    assert product["precio"] == "90.00"
    assert product["costo_receta"] == "25.00"
    assert product["ganancia"] == "65.00"


def test_catalog_gain_is_null_when_recipe_cost_is_unavailable(monkeypatch) -> None:
    def fake_fetch_rows(sql, parameters=()):
        if "COUNT_BIG(*) AS total" in sql:
            return [{"total": 1}]
        if "FROM dbo.productos p" in sql:
            return [
                {
                    "idproducto": "P1",
                    "descripcion": "Pasta",
                    "product_price": "90.00",
                }
            ]
        if "FROM dbo.costos c" in sql:
            return []
        raise AssertionError(f"Unexpected query: {sql}")

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/catalog/products?include_suspended=true")

    assert response.status_code == 200
    product = response.json()["items"][0]
    assert product["ganancia"] is None
    assert product["costo_receta"] is None
    assert product["price_cost_ratio"] is None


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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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


def test_inventory_stock_search_matches_ingredient_code_or_name(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [{"total": 1}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/stock",
        params={"warehouse_id": "3", "search": "coffee"},
    )

    assert response.status_code == 200
    assert "a.idinsumo LIKE ?" in calls[0][0]
    assert "i.descripcion LIKE ?" in calls[0][0]
    assert calls[0][1] == ("3", "%coffee%", "%coffee%")
    assert calls[1][1] == ("3", "%coffee%", "%coffee%", 0, 100)


def test_inventory_stock_ingredients_are_aggregated_across_warehouses(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        if "COUNT_BIG" in sql:
            return [{"total": 3}]
        return [
            {
                "idinsumo": "I01",
                "ingredient_description": "Coffee",
                "existencia": Decimal("12.5"),
                "warehouse_count": 2,
            }
        ]

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/stock/ingredients",
        params={"warehouse_id": "3", "search": "coffee", "limit": 1, "offset": 1},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == 3
    assert result["items"] == [
        {
            "idinsumo": "I01",
            "ingredient_description": "Coffee",
            "existencia": "12.5",
            "warehouse_count": 2,
        }
    ]
    assert "GROUP BY a.idinsumo" in calls[0][0]
    assert "SUM(COALESCE(a.existencia, 0)) AS existencia" in calls[1][0]
    assert "COUNT(DISTINCT a.idalmacen) AS warehouse_count" in calls[1][0]
    assert "GROUP BY a.idinsumo, i.descripcion" in calls[1][0]
    assert calls[0][1] == ("3", "%coffee%", "%coffee%")
    assert calls[1][1] == ("3", "%coffee%", "%coffee%", 1, 1)


def test_inventory_stock_detail_lists_each_warehouse_for_an_ingredient(
    monkeypatch,
) -> None:
    calls = []
    warehouse_rows = [
        {
            "idinsumo": "I01",
            "ingredient_description": "Coffee",
            "idalmacen": "1",
            "warehouse_name": "Principal",
            "existencia": Decimal("8"),
        },
        {
            "idinsumo": "I01",
            "ingredient_description": "Coffee",
            "idalmacen": "2",
            "warehouse_name": "Barra",
            "existencia": Decimal("4.5"),
        },
    ]

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return warehouse_rows

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get("/api/v1/inventory/stock/ingredients/I01/warehouses")

    assert response.status_code == 200
    result = response.json()
    assert result["count"] == 2
    assert [row["warehouse_name"] for row in result["items"]] == [
        "Principal",
        "Barra",
    ]
    assert [row["existencia"] for row in result["items"]] == ["8", "4.5"]
    assert "WHERE a.idinsumo = ?" in calls[0][0]
    assert "ORDER BY w.nombre, a.idalmacen" in calls[0][0]
    assert calls[0][1] == ("I01",)


def test_inventory_movements_search_matches_ingredient_code_or_name(monkeypatch) -> None:
    calls = []

    def fake_fetch_rows(sql, parameters=()):
        calls.append((sql, parameters))
        return [{"total": 0}] if "COUNT_BIG" in sql else []

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
    response = client.get(
        "/api/v1/inventory/movements",
        params={
            "from_date": "2026-12-01",
            "to_date": "2026-12-02",
            "warehouse_id": "3",
            "search": "coffee",
        },
    )

    assert response.status_code == 200
    assert "m.idinsumo LIKE ?" in calls[0][0]
    assert "i.descripcion LIKE ?" in calls[0][0]
    assert calls[0][1] == (
        date(2026, 12, 1),
        date(2026, 12, 2),
        "3",
        "%coffee%",
        "%coffee%",
    )
    assert calls[1][1] == (*calls[0][1], 0, 100)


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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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
        db,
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


def test_incoming_posts_are_streamed_without_persistence(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("INCOMING_POSTS_DB", str(tmp_path / "incoming.sqlite3"))
    payload = {
        "IdEmpresa": "SR10.002MX12345",
        "Ventas": [
            {
                "NumeroOrden": "51795",
                "Almacen": "2",
                "Conceptos": [{"IdProducto": "01005", "Cantidad": 1}],
                "Pagos": [{"FormaPago": "Efectivo", "Importe": 120}],
            }
        ],
    }

    class ConnectedRequest:
        async def is_disconnected(self) -> bool:
            return False

    async def verify_stream() -> None:
        events = incoming_posts._incoming_post_events(ConnectedRequest())
        assert await anext(events) == ": connected\n\n"
        try:
            response = client.post(
                "/api/v1/integrations/softrestaurant",
                json=payload,
            )
            assert response.status_code == 200
            assert response.json()["status"] == "received"
            assert response.json()["received_at"].endswith("+00:00")
            event = await anext(events)
            assert event.startswith("data: ")
            streamed = json.loads(event.removeprefix("data: ").strip())
            assert streamed["payload"] == payload
            assert streamed["received_at"] == response.json()["received_at"]
        finally:
            await events.aclose()

    asyncio.run(verify_stream())
    assert not (tmp_path / "incoming.sqlite3").exists()


@pytest.mark.parametrize(
    ("content_type", "body", "expected_status"),
    [
        ("text/plain", b'{"ok":true}', 415),
        ("application/json", b"{invalid", 400),
        ("application/json", b'{"value":NaN}', 400),
    ],
)
def test_incoming_posts_reject_invalid_content(
    content_type,
    body,
    expected_status,
) -> None:
    response = client.post(
        "/api/v1/integrations/softrestaurant",
        content=body,
        headers={"content-type": content_type},
    )

    assert response.status_code == expected_status


def test_incoming_post_rejects_body_over_one_megabyte() -> None:
    response = client.post(
        "/api/v1/integrations/softrestaurant",
        content=b" " * (1_048_576 + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413


def test_incoming_posts_page_is_available() -> None:
    response = client.get("/integration/incoming")

    assert response.status_code == 200
    assert "/api/v1/integrations/softrestaurant" in response.text
    assert "/api/v1/integrations/softrestaurant/stream" in response.text
    assert "Mensajes recibidos" in response.text


def test_dashboard_and_static_assets_are_available() -> None:
    dashboard = client.get("/dashboard")
    stylesheet = client.get("/static/dashboard.css")
    script = client.get("/static/dashboard.js")

    assert dashboard.status_code == 200
    assert dashboard.headers["content-type"].startswith("text/html")
    assert dashboard.headers["cache-control"] == "no-store"
    assert "Resumen" in dashboard.text
    assert 'id="sales-chart"' in dashboard.text
    assert "/static/dashboard.css?v=12" in dashboard.text
    assert "/static/dashboard.js?v=11" in dashboard.text
    assert 'class="overview-hero"' in dashboard.text
    assert 'class="overview-content-grid"' in dashboard.text
    assert stylesheet.status_code == 200
    assert "stats-grid" in stylesheet.text
    assert "Estado del servicio" not in dashboard.text
    assert 'id="stat-gross"' in dashboard.text
    assert 'id="stat-paid"' not in dashboard.text
    assert 'id="stat-checks"' not in dashboard.text
    assert 'id="stat-cancelled"' not in dashboard.text
    assert "weekday: \"short\"" in script.text
    assert script.status_code == 200
    assert "/api/v1/sales/summary" in script.text
    assert "/api/v1/sales/products" in script.text
    assert "/api/v1/inventory/stock/ingredients" in script.text
    assert 'id="top-products-period"' in dashboard.text
    assert 'id="top-products-order"' in dashboard.text
    assert "Por unidad" in dashboard.text
    assert "Por importe" in dashboard.text
    assert "purchaseDetailTable" in script.text
    assert "GANANCIA" in script.text
    assert 'data-product-ranking="least"' in dashboard.text
    assert 'id="top-products-more"' in dashboard.text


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

    monkeypatch.setattr(db, "_fetch_rows", fake_fetch_rows)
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

    connection_string = db._connection_string()
    assert "PWD={pass}};word};" in connection_string
    assert "Encrypt=yes;TrustServerCertificate=yes;" in connection_string


def test_json_value_preserves_decimal_precision() -> None:
    assert db._json_value(Decimal("12.300")) == "12.300"
