from datetime import date, datetime, time
from decimal import Decimal
from typing import Generic, TypedDict, TypeVar
from uuid import UUID

DatabaseValue = str | int | float | bool | Decimal | date | datetime | time | UUID | bytes | None
RowValue = DatabaseValue
RowT = TypeVar("RowT")


class PageResult(TypedDict, Generic[RowT]):
    items: list[RowT]
    total: int
    limit: int
    offset: int
    has_more: bool


class ItemListResult(TypedDict, Generic[RowT]):
    items: list[RowT]
    count: int


class SaleRow(TypedDict, total=False):
    folio: RowValue
    seriefolio: RowValue
    numcheque: RowValue
    fecha: RowValue
    cierre: RowValue
    mesa: RowValue
    nopersonas: RowValue
    idmesero: RowValue
    pagado: RowValue
    cancelado: RowValue
    total: RowValue
    subtotal: RowValue
    subtotalsinimpuestos: RowValue
    descuento: RowValue
    descuentoimporte: RowValue
    totalimpuesto1: RowValue
    totalimpuestod1: RowValue
    totalimpuestod2: RowValue
    totalimpuestod3: RowValue
    propina: RowValue
    cargo: RowValue
    totalconcargo: RowValue
    tipodeservicio: RowValue
    idarearestaurant: RowValue
    idempresa: RowValue
    idturno: RowValue


class SalesSummaryRow(TypedDict, total=False):
    sale_date: RowValue
    check_count: RowValue
    active_check_count: RowValue
    paid_count: RowValue
    cancelled_count: RowValue
    gross_total: RowValue
    paid_total: RowValue


class SalesProductRow(TypedDict, total=False):
    product_id: RowValue
    product_description: RowValue
    quantity_sold: RowValue
    sales_total: RowValue


class SaleLineRow(TypedDict, total=False):
    foliodet: RowValue
    movimiento: RowValue
    comanda: RowValue
    idproducto: RowValue
    product_description: RowValue
    cantidad: RowValue
    precio: RowValue
    preciosinimpuestos: RowValue
    descuento: RowValue
    impuesto1: RowValue
    impuesto2: RowValue
    impuesto3: RowValue
    modificador: RowValue
    mitad: RowValue
    hora: RowValue


class SalePaymentRow(TypedDict, total=False):
    idformadepago: RowValue
    payment_method: RowValue
    importe: RowValue
    propina: RowValue
    tipodecambio: RowValue


class SaleDetails(TypedDict):
    sale: SaleRow
    items: list[SaleLineRow]
    payments: list[SalePaymentRow]


class ProductGroupRow(TypedDict, total=False):
    idgrupo: RowValue
    descripcion: RowValue
    clasificacion: RowValue
    prioridad: RowValue
    product_count: RowValue


class RecipeIngredientRow(TypedDict, total=False):
    insumo: str
    cantidad: RowValue
    unidad: RowValue
    costo_unitario: RowValue
    costo_total: RowValue


class ProductRow(TypedDict, total=False):
    idproducto: RowValue
    descripcion: RowValue
    nombrecorto: RowValue
    plu: RowValue
    idgrupo: RowValue
    group_description: RowValue
    receta: RowValue
    receta_detalle: list[RecipeIngredientRow] | None
    precio: RowValue
    costo_receta: RowValue
    ganancia: RowValue
    price_cost_ratio: RowValue
    nofacturable: RowValue
    usarcomedor: RowValue
    usardomicilio: RowValue
    usarrapido: RowValue
    usarcedis: RowValue
    usarmenuelectronico: RowValue
    visible_menu: RowValue
    visible_kiosko: RowValue


class PaymentMethodRow(TypedDict, total=False):
    idformadepago: RowValue
    descripcion: RowValue
    tipo: RowValue
    visible: RowValue
    aceptapropina: RowValue
    subtipo: RowValue
    nofacturable: RowValue


class WarehouseRow(TypedDict, total=False):
    idalmacen: RowValue
    nombre: RowValue
    tipo: RowValue


class IngredientGroupRow(TypedDict, total=False):
    idgruposi: RowValue
    descripcion: RowValue


class IngredientRow(TypedDict, total=False):
    idinsumo: RowValue
    descripcion: RowValue
    idgruposi: RowValue
    unidad: RowValue
    elaborado: RowValue
    rendimientoelaborado: RowValue
    minutosalerta: RowValue
    minutospreparacion: RowValue


class IngredientPresentationRow(TypedDict, total=False):
    idinsumospresentaciones: RowValue
    descripcion: RowValue
    idinsumo: RowValue
    ingredient_description: RowValue
    idgruposi: RowValue
    rendimiento: RowValue
    unidad: RowValue


class InventoryStockRow(TypedDict, total=False):
    idinsumo: RowValue
    ingredient_description: RowValue
    idalmacen: RowValue
    warehouse_name: RowValue
    existencia: RowValue


class InventoryStockIngredientRow(TypedDict, total=False):
    idinsumo: RowValue
    ingredient_description: RowValue
    existencia: RowValue
    warehouse_count: int


class StockTargetRow(TypedDict, total=False):
    idinsumo: RowValue
    ingredient_description: RowValue
    presentation_id: RowValue
    idalmacen: RowValue
    warehouse_name: RowValue
    stockminimo: RowValue
    stockideal: RowValue
    stockmaximo: RowValue


class InventoryMovementRow(TypedDict, total=False):
    fecha: RowValue
    sale_folio: RowValue
    movement_number: RowValue
    purchase_id: RowValue
    transfer_id: RowValue
    physical_count: RowValue
    idconcepto: RowValue
    concept_description: RowValue
    idinsumo: RowValue
    ingredient_description: RowValue
    costo: RowValue
    cantidad: RowValue
    idalmacen: RowValue
    warehouse_name: RowValue
    idturno: RowValue
    presentaciondestino: RowValue


class WarehouseMovementRow(TypedDict, total=False):
    fecha: RowValue
    movement_number: RowValue
    purchase_id: RowValue
    transfer_id: RowValue
    physical_count: RowValue
    idconcepto: RowValue
    concept_description: RowValue
    idinsumo: RowValue
    ingredient_description: RowValue
    presentation_id: RowValue
    presentation_description: RowValue
    costo: RowValue
    cantidad: RowValue
    idalmacen: RowValue
    warehouse_name: RowValue
    order_id: RowValue


class PhysicalInventoryIngredientRow(TypedDict, total=False):
    idinsumo: RowValue
    descripcion: RowValue
    idgruposi: RowValue
    group_name: RowValue
    unidad: RowValue
    system_stock: RowValue


class SupplierRow(TypedDict, total=False):
    idproveedor: RowValue
    nombre: RowValue
    razonsocial: RowValue
    estatus: RowValue


class PurchaseRow(TypedDict, total=False):
    idcompra: RowValue
    idempresa: RowValue
    folio: RowValue
    fechaaplicacion: RowValue
    idproveedor: RowValue
    supplier_name: RowValue
    foliofactura: RowValue
    fechafactura: RowValue
    cancelado: RowValue
    subtotal: RowValue
    total: RowValue


class PurchaseOrderRow(TypedDict, total=False):
    idordencompra: RowValue
    idempresa: RowValue
    folio: RowValue
    fechacaptura: RowValue
    fecharecepcion: RowValue
    idproveedor: RowValue
    supplier_name: RowValue
    cancelado: RowValue
    aplicada: RowValue
    subtotal: RowValue
    total: RowValue


class PurchaseLineRow(TypedDict, total=False):
    idinsumo: RowValue
    ingredient_description: RowValue
    idalmacen: RowValue
    warehouse_name: RowValue
    costo: RowValue
    cantidad: RowValue
    descuento: RowValue
    impuesto1: RowValue
    impuesto1importe: RowValue
    impuesto2: RowValue
    impuesto2importe: RowValue
    impuesto3: RowValue
    impuesto3importe: RowValue
    importesinimpuestos: RowValue
    importeconimpuestos: RowValue


class PurchaseDetails(TypedDict):
    purchase: PurchaseRow
    items: list[PurchaseLineRow]


class PurchaseOrderDetails(TypedDict):
    order: PurchaseOrderRow
    items: list[PurchaseLineRow]
