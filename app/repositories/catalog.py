from typing import Any, Literal, cast

from ..models import (
    ItemListResult,
    PageResult,
    PaymentMethodRow,
    ProductGroupRow,
    ProductRow,
)
from .base import BaseRepository


class CatalogRepository(BaseRepository):
    def list_product_groups(self) -> ItemListResult[ProductGroupRow]:
        items = self.query(
            """
            SELECT g.idgrupo, g.descripcion, g.clasificacion, g.prioridad,
                   COUNT(p.idproducto) AS product_count
            FROM dbo.grupos g
            LEFT JOIN dbo.productos p ON p.idgrupo = g.idgrupo
            GROUP BY g.idgrupo, g.descripcion, g.clasificacion, g.prioridad
            ORDER BY g.descripcion, g.idgrupo
            """
        )
        return cast(
            ItemListResult[ProductGroupRow],
            {"items": items, "count": len(items)},
        )

    def list_products(
        self,
        search: str | None,
        group_id: str | None,
        available_for: Literal[
            "quick", "delivery", "dine_in", "cedis", "online_menu", "kiosk"
        ]
        | None,
        limit: int,
        offset: int,
    ) -> PageResult[ProductRow]:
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
        count_rows = self.query(
            f"SELECT COUNT_BIG(*) AS total FROM dbo.productos p{where}",
            tuple(parameters),
        )
        items = self.query(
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
        return cast(
            PageResult[ProductRow],
            self.page_result(items, int(count_rows[0]["total"]), limit, offset),
        )

    def list_payment_methods(self) -> ItemListResult[PaymentMethodRow]:
        items = self.query(
            """
            SELECT idformadepago, descripcion, tipo, visible, aceptapropina,
                   subtipo, nofacturable
            FROM dbo.formasdepago
            WHERE ISNULL(visible, 0) = 1
            ORDER BY prioridadboton, descripcion, idformadepago
            """
        )
        return cast(
            ItemListResult[PaymentMethodRow],
            {"items": items, "count": len(items)},
        )
