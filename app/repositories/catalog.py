from decimal import Decimal
from typing import Any, Literal, cast

from ..models import (
    ItemListResult,
    PageResult,
    PaymentMethodRow,
    ProductGroupRow,
    ProductRow,
    RecipeIngredientRow,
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
        include_suspended: bool,
        limit: int,
        offset: int,
    ) -> PageResult[ProductRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if not include_suspended:
            clauses.append(
                """
                NOT EXISTS (
                    SELECT 1
                    FROM dbo.ProductViewSRX suspended_product
                    WHERE suspended_product.idproducto = p.idproducto
                      AND suspended_product.IsBlockedInSr = 1
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM dbo.grupos disabled_group
                    WHERE disabled_group.idgrupo = p.idgrupo
                      AND UPPER(LTRIM(RTRIM(disabled_group.descripcion)))
                          IN ('DESHABILITADOS', 'SUSPENDIDOS')
                )
                """.strip()
            )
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
                   g.descripcion AS group_description, pd.precio AS product_price,
                   p.nofacturable,
                   p.usarcomedor, p.usardomicilio, p.usarrapido, p.usarcedis,
                   p.usarmenuelectronico, p.visible_menu, p.visible_kiosko
            FROM dbo.productos p
            LEFT JOIN dbo.grupos g ON g.idgrupo = p.idgrupo
            LEFT JOIN dbo.productosdetalle pd ON pd.idproducto = p.idproducto
            {where}
            ORDER BY p.descripcion, p.idproducto
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            """,
            (*parameters, offset, limit),
        )
        for item in items:
            item["receta"] = None
            item["receta_detalle"] = None
            item["precio"] = None
            item["costo_receta"] = None
            item["ganancia"] = None
            item["price_cost_ratio"] = None

        if items:
            product_ids = [item["idproducto"] for item in items]
            placeholders = ", ".join("?" for _ in product_ids)
            recipe_rows = self.query(
                f"""
                SELECT c.idproducto, i.descripcion AS ingredient_description,
                       c.cantidad, i.unidad,
                       d.costopromedio AS ingredient_unit_cost
                FROM dbo.costos c
                INNER JOIN dbo.insumos i ON i.idinsumo = c.idinsumo
                LEFT JOIN dbo.insumosdetalle d
                  ON d.idinsumo = c.idinsumo AND d.idempresa = c.idempresa
                WHERE c.idproducto IN ({placeholders})
                ORDER BY c.idproducto, i.descripcion, c.idinsumo
                """,
                tuple(product_ids),
            )
            ingredients_by_product: dict[str, list[str]] = {}
            recipe_details_by_product: dict[str, list[RecipeIngredientRow]] = {}
            recipe_cost_by_product: dict[str, Decimal] = {}
            incomplete_recipe_costs: set[str] = set()

            for row in recipe_rows:
                product_id = str(row["idproducto"])
                quantity = Decimal(str(row["cantidad"]))
                unit = str(row["unidad"]).strip() if row["unidad"] else ""
                description = str(row["ingredient_description"])
                ingredient = " ".join(
                    part
                    for part in (
                        format(quantity.normalize(), "f"),
                        unit,
                        description,
                    )
                    if part
                )
                ingredients_by_product.setdefault(product_id, []).append(ingredient)

                unit_cost = row["ingredient_unit_cost"]
                unit_cost_decimal = (
                    Decimal(str(unit_cost)) if unit_cost is not None else None
                )
                line_cost = (
                    quantity * unit_cost_decimal
                    if unit_cost_decimal is not None
                    else None
                )
                recipe_details_by_product.setdefault(product_id, []).append(
                    {
                        "insumo": description,
                        "cantidad": format(quantity.normalize(), "f"),
                        "unidad": unit,
                        "costo_unitario": (
                            str(unit_cost_decimal)
                            if unit_cost_decimal is not None
                            else None
                        ),
                        "costo_total": str(line_cost) if line_cost is not None else None,
                    }
                )
                if unit_cost is None:
                    incomplete_recipe_costs.add(product_id)
                    continue
                recipe_cost_by_product[product_id] = (
                    recipe_cost_by_product.get(product_id, Decimal(0))
                    + line_cost
                )

            for item in items:
                product_id = str(item["idproducto"])
                ingredients = ingredients_by_product.get(product_id)
                item["receta_detalle"] = recipe_details_by_product.get(product_id)
                item["receta"] = ", ".join(ingredients) if ingredients else None

                recipe_cost = recipe_cost_by_product.get(product_id)
                product_price = item.pop("product_price", None)
                item["precio"] = (
                    str(product_price) if product_price is not None else None
                )
                if (
                    ingredients
                    and product_id not in incomplete_recipe_costs
                    and recipe_cost is not None
                ):
                    item["costo_receta"] = str(recipe_cost)
                    if product_price is not None:
                        item["ganancia"] = str(
                            Decimal(str(product_price)) - recipe_cost
                        )
                if (
                    ingredients
                    and product_id not in incomplete_recipe_costs
                    and product_id in recipe_cost_by_product
                    and recipe_cost
                    and recipe_cost > 0
                    and product_price is not None
                    and Decimal(str(product_price)) > 0
                ):
                    item["price_cost_ratio"] = str(
                        Decimal(str(product_price)) / recipe_cost
                    )
                else:
                    item["price_cost_ratio"] = None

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
