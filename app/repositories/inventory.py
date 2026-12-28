from datetime import date
from typing import Any, cast

from ..models import (
    IngredientGroupRow,
    IngredientPresentationRow,
    IngredientRow,
    InventoryMovementRow,
    InventoryStockIngredientRow,
    InventoryStockRow,
    ItemListResult,
    PageResult,
    StockTargetRow,
    WarehouseMovementRow,
    WarehouseRow,
)
from .base import BaseRepository


class InventoryRepository(BaseRepository):
    def list_warehouses(self) -> ItemListResult[WarehouseRow]:
        items = self.query(
            """
            SELECT idalmacen, nombre, tipo
            FROM dbo.almacen
            ORDER BY nombre, idalmacen
            """
        )
        return cast(
            ItemListResult[WarehouseRow],
            {"items": items, "count": len(items)},
        )

    def list_ingredient_groups(self) -> ItemListResult[IngredientGroupRow]:
        items = self.query(
            """
            SELECT idgruposi, descripcion
            FROM dbo.gruposi
            ORDER BY descripcion, idgruposi
            """
        )
        return cast(
            ItemListResult[IngredientGroupRow],
            {"items": items, "count": len(items)},
        )

    def list_ingredients(
        self, search: str | None, limit: int, offset: int
    ) -> PageResult[IngredientRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if search is not None:
            clauses.append("(i.idinsumo LIKE ? OR i.descripcion LIKE ?)")
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.insumos i{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[IngredientRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_ingredient_presentations(
        self,
        search: str | None,
        item_id: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[IngredientPresentationRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if search is not None:
            clauses.append(
                "(p.idinsumospresentaciones LIKE ? OR p.descripcion LIKE ?)"
            )
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern))
        if item_id is not None:
            clauses.append("p.idinsumo = ?")
            parameters.append(item_id)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.insumospresentaciones p{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[IngredientPresentationRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_inventory_stock(
        self,
        warehouse_id: str | None,
        item_id: str | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[InventoryStockRow]:
        clauses, parameters = self._stock_filters(warehouse_id, item_id, search)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.acumuladoinsumos a{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[InventoryStockRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_inventory_stock_ingredients(
        self,
        warehouse_id: str | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[InventoryStockIngredientRow]:
        clauses, parameters = self._stock_filters(warehouse_id, None, search)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"""
            SELECT COUNT_BIG(*) AS total
            FROM (
                SELECT a.idinsumo
                FROM dbo.acumuladoinsumos a
                {where}
                GROUP BY a.idinsumo
            ) stock_ingredients
            """,
            tuple(parameters),
        )
        items = self.query(
            f"""
            SELECT a.idinsumo, i.descripcion AS ingredient_description,
                   SUM(COALESCE(a.existencia, 0)) AS existencia,
                   COUNT(DISTINCT a.idalmacen) AS warehouse_count
            FROM dbo.acumuladoinsumos a
            LEFT JOIN dbo.insumos i ON i.idinsumo = a.idinsumo
            {where}
            GROUP BY a.idinsumo, i.descripcion
            ORDER BY i.descripcion, a.idinsumo
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """,
            (*parameters, offset, limit),
        )
        return cast(
            PageResult[InventoryStockIngredientRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_inventory_stock_warehouses(
        self, item_id: str, warehouse_id: str | None = None
    ) -> ItemListResult[InventoryStockRow]:
        clauses = ["a.idinsumo = ?"]
        parameters: list[Any] = [item_id]
        if warehouse_id is not None:
            clauses.append("a.idalmacen = ?")
            parameters.append(warehouse_id)
        items = self.query(
            f"""
            SELECT a.idinsumo, i.descripcion AS ingredient_description,
                   a.idalmacen, w.nombre AS warehouse_name, a.existencia
            FROM dbo.acumuladoinsumos a
            LEFT JOIN dbo.insumos i ON i.idinsumo = a.idinsumo
            LEFT JOIN dbo.almacen w ON w.idalmacen = a.idalmacen
            WHERE {" AND ".join(clauses)}
            ORDER BY w.nombre, a.idalmacen
            """,
            tuple(parameters),
        )
        return cast(
            ItemListResult[InventoryStockRow],
            {"items": items, "count": len(items)},
        )

    @staticmethod
    def _stock_filters(
        warehouse_id: str | None, item_id: str | None, search: str | None
    ) -> tuple[list[str], list[Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if warehouse_id is not None:
            clauses.append("a.idalmacen = ?")
            parameters.append(warehouse_id)
        if item_id is not None:
            clauses.append("a.idinsumo = ?")
            parameters.append(item_id)
        if search is not None:
            clauses.append(
                """
                (
                    a.idinsumo LIKE ?
                    OR EXISTS (
                        SELECT 1
                        FROM dbo.insumos i
                        WHERE i.idinsumo = a.idinsumo AND i.descripcion LIKE ?
                    )
                )
                """.strip()
            )
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern))
        return clauses, parameters

    def list_stock_targets(
        self,
        warehouse_id: str | None,
        item_id: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[StockTargetRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if warehouse_id is not None:
            clauses.append("s.idalmacen = ?")
            parameters.append(warehouse_id)
        if item_id is not None:
            clauses.append("s.idinsumo = ?")
            parameters.append(item_id)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.stockinsumos s{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[StockTargetRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_inventory_movements(
        self,
        from_date: date | None,
        to_date: date | None,
        warehouse_id: str | None,
        item_id: str | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[InventoryMovementRow]:
        clauses, parameters = self.date_filters("m.fecha", from_date, to_date)
        if warehouse_id is not None:
            clauses.append("m.idalmacen = ?")
            parameters.append(warehouse_id)
        if item_id is not None:
            clauses.append("m.idinsumo = ?")
            parameters.append(item_id)
        if search is not None:
            clauses.append(
                """
                (
                    m.idinsumo LIKE ?
                    OR EXISTS (
                        SELECT 1
                        FROM dbo.insumos i
                        WHERE i.idinsumo = m.idinsumo AND i.descripcion LIKE ?
                    )
                )
                """.strip()
            )
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.movsinv m{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[InventoryMovementRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_warehouse_movements(
        self,
        from_date: date | None,
        to_date: date | None,
        warehouse_id: str | None,
        item_id: str | None,
        limit: int,
        offset: int,
    ) -> PageResult[WarehouseMovementRow]:
        clauses, parameters = self.date_filters("m.fecha", from_date, to_date)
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
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total{from_sql}{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[WarehouseMovementRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )
