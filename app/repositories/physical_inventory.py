from datetime import date
from typing import cast

from ..models import PhysicalInventoryIngredientRow
from .base import BaseRepository


class PhysicalInventoryRepository(BaseRepository):
    def get_inventory_data(
        self,
        warehouse_id: str,
        inventory_date: date,
        include_system_stock: bool,
    ) -> tuple[str, list[PhysicalInventoryIngredientRow]] | None:
        warehouses = self.query(
            "SELECT idalmacen, nombre FROM dbo.almacen WHERE idalmacen = ?",
            (warehouse_id,),
        )
        if not warehouses:
            return None
        warehouse_name = str(warehouses[0]["nombre"])

        system_stock_select = (
            ", COALESCE(a.existencia, 0) AS system_stock"
            if include_system_stock
            else ""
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
        ingredients = self.query(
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
        return warehouse_name, cast(
            list[PhysicalInventoryIngredientRow], ingredients
        )
