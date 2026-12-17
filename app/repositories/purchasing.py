from datetime import date
from typing import Any, cast

from ..models import (
    PageResult,
    PurchaseDetails,
    PurchaseLineRow,
    PurchaseOrderDetails,
    PurchaseOrderRow,
    PurchaseRow,
    SupplierRow,
)
from .base import BaseRepository


class PurchasingRepository(BaseRepository):
    def list_suppliers(
        self, search: str | None, limit: int, offset: int
    ) -> PageResult[SupplierRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if search is not None:
            clauses.append(
                "(p.nombre LIKE ? OR p.razonsocial LIKE ? OR p.idproveedor LIKE ?)"
            )
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern, pattern))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.proveedores p{where}",
            tuple(parameters),
        )
        items = self.query(
            f"""
            SELECT p.idproveedor, p.nombre, p.razonsocial, p.estatus
            FROM dbo.proveedores p{where}
            ORDER BY p.nombre, p.idproveedor
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """,
            (*parameters, offset, limit),
        )
        return cast(
            PageResult[SupplierRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_purchases(
        self,
        from_date: date | None,
        to_date: date | None,
        supplier_id: str | None,
        cancelled: bool | None,
        limit: int,
        offset: int,
    ) -> PageResult[PurchaseRow]:
        clauses, parameters = self.date_filters(
            "h.fechaaplicacion", from_date, to_date
        )
        if supplier_id is not None:
            clauses.append("h.idproveedor = ?")
            parameters.append(supplier_id)
        if cancelled is not None:
            clauses.append("ISNULL(h.cancelado, 0) = ?")
            parameters.append(cancelled)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.compras h{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[PurchaseRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_purchase_orders(
        self,
        from_date: date | None,
        to_date: date | None,
        supplier_id: str | None,
        cancelled: bool | None,
        limit: int,
        offset: int,
    ) -> PageResult[PurchaseOrderRow]:
        clauses, parameters = self.date_filters(
            "h.fechacaptura", from_date, to_date
        )
        if supplier_id is not None:
            clauses.append("h.idproveedor = ?")
            parameters.append(supplier_id)
        if cancelled is not None:
            clauses.append("ISNULL(h.cancelado, 0) = ?")
            parameters.append(cancelled)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.ordenescompra h{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[PurchaseOrderRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def get_purchase_order(self, order_id: int) -> PurchaseOrderDetails | None:
        headers = self.query(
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
            return None
        items = self.query(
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
        return cast(
            PurchaseOrderDetails,
            {
                "order": headers[0],
                "items": cast(list[PurchaseLineRow], items),
            },
        )

    def get_purchase(self, purchase_id: int) -> PurchaseDetails | None:
        headers = self.query(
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
            return None
        items = self.query(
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
        return cast(
            PurchaseDetails,
            {
                "purchase": headers[0],
                "items": cast(list[PurchaseLineRow], items),
            },
        )
