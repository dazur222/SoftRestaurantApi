from datetime import date
from typing import cast

from ..models import (
    ItemListResult,
    PageResult,
    SaleDetails,
    SaleLineRow,
    SalePaymentRow,
    SaleRow,
    SalesSummaryRow,
)
from .base import BaseRepository


class SalesRepository(BaseRepository):
    def list_sales(
        self,
        from_date: date | None,
        to_date: date | None,
        paid: bool | None,
        cancelled: bool | None,
        limit: int,
        offset: int,
    ) -> PageResult[SaleRow]:
        clauses, parameters = self.date_filters("h.fecha", from_date, to_date)
        if paid is not None:
            clauses.append("ISNULL(h.pagado, 0) = ?")
            parameters.append(paid)
        if cancelled is not None:
            clauses.append("ISNULL(h.cancelado, 0) = ?")
            parameters.append(cancelled)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""

        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.cheques h{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[SaleRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def sales_summary(
        self,
        from_date: date | None,
        to_date: date | None,
        limit: int,
    ) -> ItemListResult[SalesSummaryRow]:
        clauses, parameters = self.date_filters("h.fecha", from_date, to_date)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        items = self.query(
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
        return cast(
            ItemListResult[SalesSummaryRow],
            {"items": items, "count": len(items)},
        )

    def get_sale(self, folio: int) -> SaleDetails | None:
        headers = self.query(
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
            return None

        items = self.query(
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
        payments = self.query(
            """
            SELECT p.idformadepago, f.descripcion AS payment_method,
                   p.importe, p.propina, p.tipodecambio
            FROM dbo.chequespagos p
            LEFT JOIN dbo.formasdepago f ON f.idformadepago = p.idformadepago
            WHERE p.folio = ?
            """,
            (folio,),
        )
        return cast(
            SaleDetails,
            {
                "sale": headers[0],
                "items": cast(list[SaleLineRow], items),
                "payments": cast(list[SalePaymentRow], payments),
            },
        )
