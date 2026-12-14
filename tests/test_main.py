from datetime import date
from decimal import Decimal
from unittest.mock import Mock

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
