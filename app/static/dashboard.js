const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const PAGE_SIZE = 50;
const pageState = { sales: 0, inventory: 0, purchasing: 0, catalog: 0 };
const dataState = { sales: [], inventory: [], purchasing: [], catalog: [] };
let inventoryTab = "stock";
let purchaseTab = "purchases";
let currentView = "overview";
let warehouses = [];
let groups = [];
let productRanking = "best";
let showMoreProducts = false;
function includeSuspendedProducts() {
  return $("#product-suspended")?.value === "true";
}

const viewNames = {
  overview: "Resumen",
  sales: "Ventas",
  inventory: "Inventario",
  purchasing: "Compras",
  catalog: "Productos",
  reports: "Reportes",
};

function localDate(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function formatNumber(value) {
  const number = Number(value);
  return Number.isFinite(number) ? new Intl.NumberFormat("es-MX", { maximumFractionDigits: 2 }).format(number) : "—";
}

function formatMoney(value) {
  const number = Number(value);
  return Number.isFinite(number) ? new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN", maximumFractionDigits: 2 }).format(number) : "—";
}

function formatDate(value) {
  if (!value) return "—";
  const dateText = String(value);
  const date = /^\d{4}-\d{2}-\d{2}$/.test(dateText)
    ? new Date(`${dateText}T12:00:00`)
    : new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : new Intl.DateTimeFormat("es-MX", { dateStyle: "medium" }).format(date);
}

function escapeCsv(value) {
  const text = value == null ? "" : String(value);
  const isNumber = /^[-+]?\d+(?:\.\d+)?$/.test(text);
  const safeText = !isNumber && /^[\t\r ]*[=+\-@]/.test(text) ? `'${text}` : text;
  return `"${safeText.replaceAll('"', '""')}"`;
}

function setError(message) {
  const box = $("#global-error");
  box.textContent = message;
  box.classList.remove("hidden");
}

function clearError() {
  $("#global-error").classList.add("hidden");
}

async function api(path, params = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== "" && value !== null && value !== undefined) query.set(key, value);
  }
  const url = query.size ? `${path}?${query}` : path;
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`El servidor respondió con un formato inesperado (${response.status}).`);
  }
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : `Error ${response.status}`;
    throw new Error(detail);
  }
  return payload;
}

function dateParams() {
  return { from_date: $("#date-from").value, to_date: $("#date-to").value };
}

function cell(value, className = "") {
  const td = document.createElement("td");
  if (className) td.className = className;
  td.textContent = value == null || value === "" ? "—" : String(value);
  return td;
}

function renderTable(headId, bodyId, columns, rows, emptyMessage = "No hay datos para mostrar.") {
  const head = document.getElementById(headId);
  const body = document.getElementById(bodyId);
  head.replaceChildren();
  body.replaceChildren();
  const headerRow = document.createElement("tr");
  for (const column of columns) {
    const th = document.createElement("th");
    th.textContent = column.label;
    headerRow.append(th);
  }
  head.append(headerRow);
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = cell(emptyMessage, "empty-row");
    td.colSpan = columns.length;
    tr.append(td);
    body.append(tr);
    return;
  }
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const column of columns) {
      if (column.render) tr.append(column.render(row));
      else tr.append(cell(column.value ? column.value(row) : row[column.key], column.className || ""));
    }
    body.append(tr);
  }
}

function badgeColumn(key, labels) {
  return {
    label: key === "pagado" ? "Pago" : "Estado",
    render(row) {
      const truthy = isFlagSet(row[key]);
      const text = labels[truthy ? "true" : "false"];
      const td = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = `badge ${key === "cancelado" ? (truthy ? "danger" : "success") : (truthy ? "success" : "neutral")}`;
      badge.textContent = text;
      td.append(badge);
      return td;
    },
  };
}

function isFlagSet(value) {
  return value === true || value === 1 || value === "1" || value === "true";
}

function renderPagination(id, total, offset, key, reload) {
  const target = document.getElementById(id);
  target.replaceChildren();
  const start = total ? offset + 1 : 0;
  const end = Math.min(offset + PAGE_SIZE, total);
  const label = document.createElement("span");
  label.textContent = `${start}–${end} de ${formatNumber(total)}`;
  const previous = document.createElement("button");
  previous.type = "button";
  previous.textContent = "Anterior";
  previous.disabled = offset === 0;
  previous.addEventListener("click", () => { pageState[key] = Math.max(0, offset - PAGE_SIZE); reload(); });
  const next = document.createElement("button");
  next.type = "button";
  next.textContent = "Siguiente";
  next.disabled = offset + PAGE_SIZE >= total;
  next.addEventListener("click", () => { pageState[key] = offset + PAGE_SIZE; reload(); });
  target.append(label, previous, next);
}

function setStatus(connected, message) {
  for (const selector of ["#sidebar-status-dot", "#top-status-dot"]) {
    const dot = $(selector);
    dot.classList.toggle("online", connected);
    dot.classList.toggle("offline", !connected);
  }
  $("#sidebar-status").textContent = connected ? "Conectado" : "Sin conexión";
  $("#top-status").textContent = message;
}

async function loadStatus() {
  try {
    await api("/api/v1/status");
    setStatus(true, "Base de datos conectada");
  } catch {
    setStatus(false, "Base de datos no disponible");
  }
}

function drawSalesChart(items) {
  const container = $("#sales-chart");
  container.replaceChildren();
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "chart-empty";
    empty.textContent = "No hay ventas en el periodo seleccionado.";
    container.append(empty);
    return;
  }
  const ordered = [...items].sort((a, b) => String(a.sale_date).localeCompare(String(b.sale_date)));
  const width = Math.max(container.clientWidth || 600, 360);
  const height = 220;
  const pad = { top: 14, right: 8, bottom: 51, left: 44 };
  const chartWidth = width - pad.left - pad.right;
  const chartHeight = height - pad.top - pad.bottom;
  const values = ordered.map((item) => Number(item.gross_total) || 0);
  const max = Math.max(...values, 1);
  const step = chartWidth / ordered.length;
  const barWidth = Math.max(3, Math.min(20, step * 0.62));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Ventas brutas por día");
  for (let index = 0; index <= 3; index += 1) {
    const y = pad.top + chartHeight * index / 3;
    const line = document.createElementNS(svg.namespaceURI, "line");
    line.setAttribute("x1", pad.left);
    line.setAttribute("x2", width - pad.right);
    line.setAttribute("y1", y);
    line.setAttribute("y2", y);
    line.setAttribute("class", "chart-grid");
    svg.append(line);
    const label = document.createElementNS(svg.namespaceURI, "text");
    label.setAttribute("x", pad.left - 7);
    label.setAttribute("y", y + 3);
    label.setAttribute("text-anchor", "end");
    label.setAttribute("class", "chart-label");
    label.textContent = formatNumber(max * (3 - index) / 3);
    svg.append(label);
  }
  const labelCount = Math.min(7, ordered.length);
  const labeledIndexes = new Set(
    Array.from({ length: labelCount }, (_, labelIndex) => (
      labelCount === 1
        ? 0
        : Math.round(labelIndex * (ordered.length - 1) / (labelCount - 1))
    )),
  );
  ordered.forEach((item, index) => {
    const value = Number(item.gross_total) || 0;
    const barHeight = Math.max(value ? 2 : 0, value / max * chartHeight);
    const x = pad.left + step * index + (step - barWidth) / 2;
    const rect = document.createElementNS(svg.namespaceURI, "rect");
    rect.setAttribute("x", x);
    rect.setAttribute("y", pad.top + chartHeight - barHeight);
    rect.setAttribute("width", barWidth);
    rect.setAttribute("height", barHeight);
    rect.setAttribute("rx", Math.min(3, barWidth / 2));
    rect.setAttribute("class", "chart-bar");
    const tooltip = document.createElementNS(svg.namespaceURI, "title");
    tooltip.textContent = `${formatDate(item.sale_date)} · ${formatMoney(value)} · ${formatNumber(item.active_check_count)} tickets`;
    rect.append(tooltip);
    svg.append(rect);
    if (labeledIndexes.has(index)) {
      const date = new Date(`${item.sale_date}T00:00:00`);
      const xLabel = pad.left + step * index + step / 2;
      const dateLabel = document.createElementNS(svg.namespaceURI, "text");
      dateLabel.setAttribute("x", xLabel);
      dateLabel.setAttribute("y", height - 27);
      dateLabel.setAttribute("text-anchor", "middle");
      dateLabel.setAttribute("class", "chart-label");
      dateLabel.textContent = new Intl.DateTimeFormat("es-MX", { day: "2-digit", month: "short" }).format(date);
      svg.append(dateLabel);
      const weekdayLabel = document.createElementNS(svg.namespaceURI, "text");
      weekdayLabel.setAttribute("x", xLabel);
      weekdayLabel.setAttribute("y", height - 8);
      weekdayLabel.setAttribute("text-anchor", "middle");
      weekdayLabel.setAttribute("class", "chart-label chart-weekday-label");
      weekdayLabel.textContent = new Intl.DateTimeFormat("es-MX", { weekday: "short" }).format(date).replace(".", "");
      svg.append(weekdayLabel);
    }
  });
  container.append(svg);
}

async function loadOverview() {
  clearError();
  try {
    const [summary, sales] = await Promise.all([
      api("/api/v1/sales/summary", { ...dateParams(), limit: 366 }),
      api("/api/v1/sales", { ...dateParams(), limit: 8, offset: 0 }),
    ]);
    const items = summary.items || [];
    const gross = items.reduce((sum, item) => sum + (Number(item.gross_total) || 0), 0);
    $("#stat-gross").textContent = formatMoney(gross);
    $("#stat-period").textContent = `${formatDate($("#date-from").value)} – ${formatDate($("#date-to").value)}`;
    drawSalesChart(items);
    const columns = [
      { label: "FOLIO", key: "folio", className: "cell-primary" },
      { label: "FECHA", value: (row) => formatDate(row.fecha) },
      { label: "MESA", key: "mesa" },
      { label: "TOTAL", value: (row) => formatMoney(row.total), className: "amount" },
      { label: "PAGO", ...badgeColumn("pagado", { true: "Pagado", false: "Pendiente" }) },
      { label: "", render: (row) => {
        const td = document.createElement("td");
        const button = document.createElement("button");
        button.className = "table-action";
        button.textContent = "Ver detalle";
        button.addEventListener("click", () => showSaleDetail(row.folio));
        td.append(button);
        return td;
      } },
    ];
    renderTable("overview-head", "overview-body", columns, sales.items || []);
    await loadTopProducts();
  } catch (error) {
    setError(`No se pudo cargar el resumen: ${error.message}`);
    $("#sales-chart").innerHTML = '<div class="chart-empty">No fue posible cargar el gráfico.</div>';
  }
}

async function loadTopProducts() {
  const columns = [
    { label: "PRODUCTO", value: (row) => row.product_description || row.product_id, className: "cell-primary" },
    { label: "UNIDADES", value: (row) => formatNumber(row.quantity_sold), className: "amount" },
    { label: "IMPORTE", value: (row) => formatMoney(row.sales_total), className: "amount" },
  ];
  const period = productRankingDateRange();
  $("#top-products-period-label").textContent = `${productRankingPeriodLabel()} · ${formatDate(period.from_date)} – ${formatDate(period.to_date)}`;
  try {
    const result = await api("/api/v1/sales/products", {
      ...period,
      order_by: $("#top-products-order").value,
      direction: productRanking === "best" ? "desc" : "asc",
      limit: showMoreProducts ? 20 : 5,
    });
    const rows = result.items || [];
    renderTable("top-products-head", "top-products-body", columns, rows, "No hay productos vendidos en el periodo seleccionado.");
    const moreButton = $("#top-products-more");
    moreButton.classList.toggle("hidden", showMoreProducts ? rows.length <= 5 : rows.length < 5);
    moreButton.textContent = showMoreProducts ? "Ver menos productos" : "Ver más productos";
  } catch (error) {
    setError(`No se pudieron cargar los productos más vendidos: ${error.message}`);
    renderTable("top-products-head", "top-products-body", columns, [], "No fue posible cargar el ranking.");
    $("#top-products-more").classList.add("hidden");
  }
}

function productRankingDateRange() {
  const period = $("#top-products-period").value;
  if (period === "dashboard") return dateParams();

  const today = new Date();
  if (period === "last_7_days") {
    const sevenDaysAgo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 6);
    return { from_date: localDate(sevenDaysAgo), to_date: localDate(today) };
  }
  const mondayOffset = (today.getDay() + 6) % 7;
  const thisMonday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - mondayOffset);
  if (period === "last_week") {
    const lastMonday = new Date(thisMonday.getFullYear(), thisMonday.getMonth(), thisMonday.getDate() - 7);
    const lastSunday = new Date(thisMonday.getFullYear(), thisMonday.getMonth(), thisMonday.getDate() - 1);
    return { from_date: localDate(lastMonday), to_date: localDate(lastSunday) };
  }
  if (period === "this_month") {
    return { from_date: localDate(new Date(today.getFullYear(), today.getMonth(), 1)), to_date: localDate(today) };
  }
  return { from_date: localDate(thisMonday), to_date: localDate(today) };
}

function productRankingPeriodLabel() {
  return {
    last_7_days: "Últimos 7 días",
    this_week: "Semana actual",
    last_week: "Semana pasada",
    this_month: "Este mes",
    dashboard: "Periodo del tablero",
  }[$("#top-products-period").value];
}

async function loadSales() {
  clearError();
  const offset = pageState.sales;
  const [orderBy, direction] = $("#sales-order").value.split("_");
  try {
    const result = await api("/api/v1/sales", {
      ...dateParams(), paid: $("#sales-paid").value, cancelled: $("#sales-cancelled").value,
      order_by: orderBy, direction, limit: PAGE_SIZE, offset,
    });
    dataState.sales = result.items || [];
    $("#sales-count").textContent = `${formatNumber(result.total)} tickets encontrados`;
    renderTable("sales-head", "sales-body", [
      { label: "FOLIO", key: "folio", className: "cell-primary" },
      { label: "FECHA", value: (row) => formatDate(row.fecha) },
      { label: "MESA", key: "mesa" },
      { label: "SERVICIO", key: "tipodeservicio" },
      { label: "TOTAL", value: (row) => formatMoney(row.total), className: "amount" },
      { label: "PAGO", ...badgeColumn("pagado", { true: "Pagado", false: "Pendiente" }) },
      { label: "ESTADO", ...badgeColumn("cancelado", { true: "Cancelado", false: "Activo" }) },
      { label: "", render: (row) => {
        const td = document.createElement("td");
        const button = document.createElement("button");
        button.className = "table-action";
        button.textContent = "Detalle";
        button.addEventListener("click", () => showSaleDetail(row.folio));
        td.append(button);
        return td;
      } },
    ], dataState.sales);
    renderPagination("sales-pagination", result.total, offset, "sales", loadSales);
  } catch (error) {
    setError(`No se pudieron cargar las ventas: ${error.message}`);
  }
}

async function showSaleDetail(folio) {
  const dialog = $("#detail-dialog");
  $("#detail-title").textContent = `Ticket ${folio}`;
  $("#detail-content").textContent = "Cargando detalle...";
  dialog.showModal();
  try {
    const detail = await api(`/api/v1/sales/${encodeURIComponent(folio)}`);
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(detail, null, 2);
    $("#detail-content").replaceChildren(pre);
  } catch (error) {
    $("#detail-content").textContent = `No se pudo cargar el detalle: ${error.message}`;
  }
}

async function showInventoryStockDetail(item) {
  const itemId = item.idinsumo;
  const description = item.ingredient_description || itemId;
  $("#detail-title").textContent = `Existencias por almacén · ${description}`;
  $("#detail-content").textContent = "Cargando detalle...";
  $("#detail-dialog").showModal();
  try {
    const detail = await api(
      `/api/v1/inventory/stock/ingredients/${encodeURIComponent(itemId)}/warehouses`,
      { warehouse_id: $("#warehouse-filter").value },
    );
    const items = detail.items || [];
    const total = items.reduce((sum, row) => sum + (Number(row.existencia) || 0), 0);
    const summary = document.createElement("div");
    summary.className = "stock-detail-summary";
    for (const [label, value, totalField] of [
      ["Insumo", description, false],
      ["Clave", itemId, false],
      ["Existencia total", formatNumber(total), true],
      ["Almacenes", formatNumber(detail.count), false],
    ]) {
      const field = document.createElement("article");
      field.className = `stock-detail-field${totalField ? " total" : ""}`;
      const fieldLabel = document.createElement("span");
      fieldLabel.textContent = label;
      const fieldValue = document.createElement("strong");
      fieldValue.textContent = value == null || value === "" ? "—" : String(value);
      field.append(fieldLabel, fieldValue);
      summary.append(field);
    }
    $("#detail-content").replaceChildren(summary, inventoryWarehouseTable(items));
  } catch (error) {
    $("#detail-content").textContent = `No se pudo cargar el detalle por almacén: ${error.message}`;
  }
}

function inventoryWarehouseTable(items) {
  const wrap = document.createElement("div");
  wrap.className = "table-wrap stock-detail-table";
  const table = document.createElement("table");
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const label of ["ALMACÉN", "EXISTENCIA"]) {
    const th = document.createElement("th");
    th.textContent = label;
    headerRow.append(th);
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  if (!items.length) {
    const row = document.createElement("tr");
    const empty = cell("No hay existencias registradas en almacenes.", "empty-row");
    empty.colSpan = 2;
    row.append(empty);
    body.append(row);
  } else {
    for (const item of items) {
      const row = document.createElement("tr");
      row.append(
        cell(item.warehouse_name || item.idalmacen),
        cell(formatNumber(item.existencia), "amount"),
      );
      body.append(row);
    }
  }
  table.append(head, body);
  wrap.append(table);
  return wrap;
}

function inventoryEndpoint() {
  return {
    stock: "/api/v1/inventory/stock/ingredients",
    movements: "/api/v1/inventory/movements",
    ingredients: "/api/v1/inventory/ingredients",
  }[inventoryTab];
}

async function loadInventory() {
  clearError();
  const offset = pageState.inventory;
  const warehouse = $("#warehouse-filter").value;
  const search = $("#inventory-search").value.trim();
  const params = { limit: PAGE_SIZE, offset };
  if (inventoryTab === "stock" || inventoryTab === "movements") params.warehouse_id = warehouse;
  if (inventoryTab === "movements") Object.assign(params, dateParams());
  if (search) params.search = search;
  try {
    const result = await api(inventoryEndpoint(), params);
    dataState.inventory = result.items || [];
    const config = {
      stock: {
        title: "Existencias actuales",
        columns: [
          { label: "INSUMO", value: (row) => row.ingredient_description || row.idinsumo, className: "cell-primary" },
          { label: "CLAVE", key: "idinsumo" },
          { label: "EXISTENCIA", value: (row) => formatNumber(row.existencia), className: "amount" },
          { label: "ALMACENES", render: (row) => {
            const count = Number(row.warehouse_count) || 0;
            const button = document.createElement("button");
            button.type = "button";
            button.className = "table-action stock-detail-action";
            button.textContent = `Ver ${formatNumber(count)} ${count === 1 ? "almacén" : "almacenes"}`;
            button.setAttribute(
              "aria-label",
              `Ver existencias de ${row.ingredient_description || row.idinsumo} por almacén`,
            );
            button.addEventListener("click", () => showInventoryStockDetail(row));
            const td = document.createElement("td");
            td.append(button);
            return td;
          } },
        ],
      },
      movements: {
        title: "Movimientos de inventario",
        columns: [
          { label: "FECHA", value: (row) => formatDate(row.fecha) },
          { label: "INSUMO", value: (row) => row.ingredient_description || row.idinsumo, className: "cell-primary" },
          { label: "CONCEPTO", value: (row) => row.concept_description || row.idconcepto },
          { label: "ALMACÉN", value: (row) => row.warehouse_name || row.idalmacen },
          { label: "CANTIDAD", value: (row) => formatNumber(row.cantidad), className: "amount" },
          { label: "COSTO", value: (row) => formatMoney(row.costo) },
          { label: "FOLIO VENTA", key: "sale_folio" },
          { label: "COMPRA", key: "purchase_id" },
        ],
      },
      ingredients: {
        title: "Catálogo de insumos",
        columns: [
          { label: "CLAVE", key: "idinsumo", className: "cell-primary" },
          { label: "DESCRIPCIÓN", key: "descripcion" },
          { label: "GRUPO", key: "idgruposi" },
          { label: "UNIDAD", key: "unidad" },
          { label: "ELABORADO", value: (row) => row.elaborado ? "Sí" : "No" },
        ],
      },
    }[inventoryTab];
    $("#inventory-table-title").textContent = config.title;
    const countLabel = inventoryTab === "stock" ? "insumos" : "registros";
    $("#inventory-count").textContent = `${formatNumber(result.total)} ${countLabel}`;
    renderTable("inventory-head", "inventory-body", config.columns, dataState.inventory);
    renderPagination("inventory-pagination", result.total, offset, "inventory", loadInventory);
  } catch (error) {
    setError(`No se pudo cargar el inventario: ${error.message}`);
  }
}

async function loadPurchasing() {
  clearError();
  const offset = pageState.purchasing;
  const endpoint = purchaseTab === "orders" ? "/api/v1/purchases/orders" : "/api/v1/purchases";
  const resultKey = purchaseTab === "orders" ? "order" : "purchase";
  try {
    const result = await api(endpoint, {
      ...dateParams(),
      supplier_id: $("#supplier-filter").value.trim(),
      cancelled: $("#purchase-cancelled").value,
      limit: PAGE_SIZE,
      offset,
    });
    dataState.purchasing = result.items || [];
    $("#purchasing-table-title").textContent = purchaseTab === "orders" ? "Órdenes de compra" : "Compras aplicadas";
    $("#purchasing-count").textContent = `${formatNumber(result.total)} documentos`;
    const columns = purchaseTab === "orders" ? [
      { label: "ORDEN", key: "idordencompra", className: "cell-primary" },
      { label: "FOLIO", key: "folio" },
      { label: "FECHA", value: (row) => formatDate(row.fechacaptura) },
      { label: "PROVEEDOR", value: (row) => row.supplier_name || row.idproveedor },
      { label: "TOTAL", value: (row) => formatMoney(row.total), className: "amount" },
      { label: "APLICADA", value: (row) => row.aplicada ? "Sí" : "No" },
      { label: "ESTADO", ...badgeColumn("cancelado", { true: "Cancelada", false: "Activa" }) },
      { label: "", render: (row) => detailButton(row.idordencompra, resultKey) },
    ] : [
      { label: "COMPRA", key: "idcompra", className: "cell-primary" },
      { label: "FOLIO", key: "folio" },
      { label: "FECHA", value: (row) => formatDate(row.fechaaplicacion) },
      { label: "PROVEEDOR", value: (row) => row.supplier_name || row.idproveedor },
      { label: "FACTURA", key: "foliofactura" },
      { label: "TOTAL", value: (row) => formatMoney(row.total), className: "amount" },
      { label: "ESTADO", ...badgeColumn("cancelado", { true: "Cancelada", false: "Activa" }) },
      { label: "", render: (row) => detailButton(row.idcompra, resultKey) },
    ];
    renderTable("purchasing-head", "purchasing-body", columns, dataState.purchasing);
    renderPagination("purchasing-pagination", result.total, offset, "purchasing", loadPurchasing);
  } catch (error) {
    setError(`No se pudieron cargar las compras: ${error.message}`);
  }
}

function detailButton(id, kind) {
  const td = document.createElement("td");
  const button = document.createElement("button");
  button.className = "table-action";
  button.textContent = "Detalle";
  button.addEventListener("click", () => showPurchaseDetail(id, kind));
  td.append(button);
  return td;
}

async function showPurchaseDetail(id, kind) {
  const isOrder = kind === "order";
  $("#detail-title").textContent = `${isOrder ? "Orden de compra" : "Compra"} ${id}`;
  $("#detail-content").textContent = "Cargando detalle...";
  $("#detail-dialog").showModal();
  try {
    const detail = await api(`/api/v1/purchases/${isOrder ? "orders/" : ""}${encodeURIComponent(id)}`);
    const header = detail[isOrder ? "order" : "purchase"];
    if (!header) throw new Error("La respuesta no contiene el encabezado del documento.");

    const title = isOrder ? `Orden de compra · Folio ${header.folio || id}` : `Compra · Folio ${header.folio || id}`;
    $("#detail-title").textContent = title;
    const content = $("#detail-content");
    content.replaceChildren();

    const status = isFlagSet(header.cancelado) ? "Cancelada" : "Activa";
    const fields = [
      ["Proveedor", header.supplier_name || header.idproveedor],
      ["Fecha", formatDate(isOrder ? header.fechacaptura : header.fechaaplicacion)],
      [isOrder ? "Fecha de recepción" : "Factura", isOrder ? formatDate(header.fecharecepcion) : header.foliofactura],
      ["Estado", status],
      ...(isOrder ? [["Aplicación", isFlagSet(header.aplicada) ? "Aplicada" : "Pendiente"]] : []),
      ["Subtotal", header.subtotal == null ? "—" : formatMoney(header.subtotal)],
      ["Total", header.total == null ? "—" : formatMoney(header.total)],
    ];
    const summary = document.createElement("div");
    summary.className = "purchase-detail-summary";
    for (const [label, value] of fields) {
      const field = document.createElement("article");
      field.className = `purchase-detail-field${label === "Total" ? " total" : ""}`;
      const fieldLabel = document.createElement("span");
      fieldLabel.textContent = label;
      const fieldValue = document.createElement("strong");
      fieldValue.textContent = value == null || value === "" ? "—" : String(value);
      field.append(fieldLabel, fieldValue);
      summary.append(field);
    }

    const items = Array.isArray(detail.items) ? detail.items : [];
    const itemsTitle = document.createElement("h3");
    itemsTitle.className = "purchase-detail-section-title";
    itemsTitle.textContent = `Insumos (${formatNumber(items.length)})`;
    content.append(summary, itemsTitle, purchaseDetailTable(items));
  } catch (error) {
    $("#detail-content").textContent = `No se pudo cargar el detalle: ${error.message}`;
  }
}

function purchaseDetailTable(items) {
  const columns = [
    { label: "CLAVE", value: (item) => item.idinsumo },
    { label: "INSUMO", value: (item) => item.ingredient_description || item.idinsumo },
    { label: "ALMACÉN", value: (item) => item.warehouse_name || item.idalmacen },
    { label: "CANTIDAD", value: (item) => formatNumber(item.cantidad) },
    { label: "COSTO UNITARIO", value: (item) => item.costo == null ? "—" : formatMoney(item.costo) },
    { label: "DESCUENTO", value: (item) => item.descuento == null ? "—" : formatNumber(item.descuento) },
    { label: "IMPUESTOS", value: (item) => purchaseTaxTotal(item) },
    { label: "TOTAL", value: (item) => item.importeconimpuestos == null ? "—" : formatMoney(item.importeconimpuestos) },
  ];
  const wrap = document.createElement("div");
  wrap.className = "table-wrap purchase-detail-table";
  const table = document.createElement("table");
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const column of columns) {
    const th = document.createElement("th");
    th.textContent = column.label;
    headerRow.append(th);
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  if (!items.length) {
    const row = document.createElement("tr");
    const empty = cell("No hay insumos registrados en este documento.", "empty-row");
    empty.colSpan = columns.length;
    row.append(empty);
    body.append(row);
  } else {
    for (const item of items) {
      const row = document.createElement("tr");
      for (const column of columns) {
        row.append(cell(column.value(item)));
      }
      body.append(row);
    }
  }
  table.append(head, body);
  wrap.append(table);
  return wrap;
}

function purchaseTaxTotal(item) {
  const taxes = [item.impuesto1importe, item.impuesto2importe, item.impuesto3importe]
    .filter((value) => value != null && value !== "")
    .map(Number);
  return taxes.length && taxes.every(Number.isFinite)
    ? formatMoney(taxes.reduce((total, value) => total + value, 0))
    : "—";
}

async function loadCatalog() {
  clearError();
  const offset = pageState.catalog;
  try {
    const result = await api("/api/v1/catalog/products", {
      search: $("#product-search").value.trim(),
      group_id: $("#product-group").value,
      available_for: $("#product-channel").value,
      include_suspended: includeSuspendedProducts(),
      limit: PAGE_SIZE,
      offset,
    });
    dataState.catalog = result.items || [];
    $("#catalog-count").textContent = `${formatNumber(result.total)} productos`;
    renderTable("catalog-head", "catalog-body", [
      { label: "CLAVE", key: "idproducto", className: "cell-primary" },
      { label: "PRODUCTO", key: "descripcion" },
      { label: "GRUPO", value: (row) => row.group_description || row.idgrupo },
      { label: "GANANCIA", value: (row) => row.ganancia == null ? "—" : formatMoney(row.ganancia), className: "amount" },
      {
        label: "PRECIO/COSTO",
        value: (row) => row.price_cost_ratio == null
          ? "—"
          : `${formatNumber(row.price_cost_ratio)}×`,
      },
    ], dataState.catalog);
    $$("#catalog-body tr").forEach((row, index) => {
      const product = dataState.catalog[index];
      if (!product) return;
      row.classList.add("clickable-product-row");
      row.tabIndex = 0;
      row.setAttribute("aria-label", `Ver detalle de ${product.descripcion}`);
      row.addEventListener("click", () => showProductDetail(product));
      row.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          showProductDetail(product);
        }
      });
    });
    renderPagination("catalog-pagination", result.total, offset, "catalog", loadCatalog);
  } catch (error) {
    setError(`No se pudo cargar el catálogo: ${error.message}`);
  }
}

function productMetric(label, value, tone = "", hint = "") {
  const card = document.createElement("article");
  card.className = `product-metric ${tone}`.trim();
  const title = document.createElement("span");
  title.textContent = label;
  const amount = document.createElement("strong");
  amount.textContent = value;
  card.append(title, amount);
  if (hint) {
    const note = document.createElement("small");
    note.textContent = hint;
    card.append(note);
  }
  return card;
}

function showProductDetail(product) {
  $("#detail-title").textContent = product.descripcion || `Producto ${product.idproducto}`;
  const content = $("#detail-content");
  content.replaceChildren();

  const subtitle = document.createElement("p");
  subtitle.className = "product-detail-subtitle";
  subtitle.textContent = `Clave ${product.idproducto} · ${product.group_description || product.idgrupo || "Sin grupo"}`;
  const profit = product.ganancia == null ? NaN : Number(product.ganancia);
  const profitTone = !Number.isFinite(profit) ? "neutral" : profit > 0 ? "good" : profit < 0 ? "danger" : "warning";
  const ratio = product.price_cost_ratio == null ? NaN : Number(product.price_cost_ratio);
  const ratioTone = !Number.isFinite(ratio) ? "neutral" : ratio >= 3 ? "good" : ratio >= 2 ? "warning" : "danger";
  const metrics = document.createElement("div");
  metrics.className = "product-metrics";
  metrics.append(
    productMetric("Precio de venta", product.precio == null ? "—" : formatMoney(product.precio)),
    productMetric("Costo de receta", product.costo_receta == null ? "—" : formatMoney(product.costo_receta)),
    productMetric(
      "Ganancia",
      Number.isFinite(profit) ? formatMoney(profit) : "—",
      profitTone,
      "Precio de venta − costo total de receta",
    ),
    productMetric(
      "Precio / costo",
      Number.isFinite(ratio) ? `${formatNumber(ratio)}×` : "—",
      ratioTone,
      "Precio de venta ÷ costo total de receta",
    ),
  );

  const recipeHeading = document.createElement("h3");
  recipeHeading.className = "product-recipe-title";
  recipeHeading.textContent = "Insumos de la receta";
  const ingredients = Array.isArray(product.receta_detalle) ? product.receta_detalle : [];
  const contentParts = [subtitle, metrics, recipeHeading];
  if (!ingredients.length) {
    const empty = document.createElement("p");
    empty.className = "product-recipe-empty";
    empty.textContent = "Este producto no tiene receta registrada.";
    contentParts.push(empty);
  } else {
    const list = document.createElement("ul");
    list.className = "product-recipe-list";
    const recipeCost = Number(product.costo_receta);
    for (const ingredient of ingredients) {
      const item = document.createElement("li");
      item.className = "product-recipe-item";
      const info = document.createElement("div");
      info.className = "product-ingredient-info";
      const name = document.createElement("strong");
      name.textContent = ingredient.insumo || "Insumo";
      const amount = document.createElement("small");
      amount.textContent = `${[ingredient.cantidad, ingredient.unidad].filter(Boolean).join(" ")} · Costo unitario: ${ingredient.costo_unitario == null ? "—" : formatMoney(ingredient.costo_unitario)}`;
      info.append(name, amount);

      const lineCost = ingredient.costo_total == null ? NaN : Number(ingredient.costo_total);
      const share = recipeCost > 0 && Number.isFinite(lineCost) ? lineCost / recipeCost : NaN;
      const cost = document.createElement("span");
      cost.className = `ingredient-cost ${!Number.isFinite(share) ? "neutral" : share >= 0.35 ? "high" : share >= 0.15 ? "medium" : "low"}`;
      cost.textContent = Number.isFinite(lineCost) ? formatMoney(lineCost) : "—";
      item.append(info, cost);
      list.append(item);
    }
    contentParts.push(list);
  }
  content.append(...contentParts);
  $("#detail-dialog").showModal();
}

function setView(name) {
  currentView = name;
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === `view-${name}`));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === name));
  $("#current-section").textContent = viewNames[name];
  if (name === "overview") loadOverview();
  if (name === "sales") loadSales();
  if (name === "inventory") loadInventory();
  if (name === "purchasing") loadPurchasing();
  if (name === "catalog") loadCatalog();
}

function setInventoryTab(tab) {
  inventoryTab = tab;
  pageState.inventory = 0;
  $$(".subnav-item[data-inventory-tab]").forEach((item) => item.classList.toggle("active", item.dataset.inventoryTab === tab));
  $("#warehouse-filter").disabled = tab === "ingredients";
  loadInventory();
}

function setPurchaseTab(tab) {
  purchaseTab = tab;
  pageState.purchasing = 0;
  $$(".subnav-item[data-purchase-tab]").forEach((item) => item.classList.toggle("active", item.dataset.purchaseTab === tab));
  loadPurchasing();
}

async function fetchAllRows(endpoint, params) {
  const rows = [];
  let offset = 0;
  while (true) {
    const result = await api(endpoint, { ...params, limit: 500, offset });
    const items = result.items || [];
    rows.push(...items);
    if (!result.has_more) return rows;
    if (!items.length) throw new Error("La API indicó que hay más registros, pero no devolvió resultados.");
    offset += items.length;
  }
}

async function exportRows(key) {
  if (key === "sales") {
    const [orderBy, direction] = $("#sales-order").value.split("_");
    return fetchAllRows("/api/v1/sales", {
      ...dateParams(), paid: $("#sales-paid").value, cancelled: $("#sales-cancelled").value,
      order_by: orderBy, direction,
    });
  }
  if (key === "inventory") {
    const params = {};
    const search = $("#inventory-search").value.trim();
    if (inventoryTab === "stock" || inventoryTab === "movements") {
      params.warehouse_id = $("#warehouse-filter").value;
    }
    if (inventoryTab === "movements") Object.assign(params, dateParams());
    if (search) params.search = search;
    return fetchAllRows(inventoryEndpoint(), params);
  }
  if (key === "purchasing") {
    return fetchAllRows(purchaseTab === "orders" ? "/api/v1/purchases/orders" : "/api/v1/purchases", {
      ...dateParams(),
      supplier_id: $("#supplier-filter").value.trim(),
      cancelled: $("#purchase-cancelled").value,
    });
  }
  return fetchAllRows("/api/v1/catalog/products", {
    search: $("#product-search").value.trim(),
    group_id: $("#product-group").value,
    available_for: $("#product-channel").value,
    include_suspended: includeSuspendedProducts(),
  });
}

async function downloadCsv(key) {
  const buttons = $$("[data-export]");
  buttons.forEach((button) => {
    if (!button.dataset.originalLabel) button.dataset.originalLabel = button.textContent;
    button.disabled = true;
    button.textContent = "Preparando...";
  });
  clearError();
  try {
    const rows = await exportRows(key);
    dataState[key] = rows;
    if (!rows.length) {
      setError("No hay registros con los filtros seleccionados para exportar.");
      return;
    }
    const headers = [...new Set(rows.flatMap((row) => Object.keys(row).filter((key) => key !== "receta_detalle")))];
    const content = [headers.map(escapeCsv).join(","), ...rows.map((row) => headers.map((header) => escapeCsv(row[header])).join(","))].join("\r\n");
    const blob = new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `softrestaurant_${key}_${localDate(new Date())}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) {
    setError(`No se pudo generar el CSV: ${error.message}`);
  } finally {
    buttons.forEach((button) => {
      button.disabled = false;
      button.textContent = button.dataset.originalLabel;
    });
  }
}

async function loadReferenceData() {
  try {
    const [warehouseResult, groupResult] = await Promise.all([
      api("/api/v1/inventory/warehouses"),
      api("/api/v1/catalog/groups"),
    ]);
    warehouses = warehouseResult.items || [];
    groups = groupResult.items || [];
    for (const id of ["warehouse-filter", "physical-warehouse"]) {
      const select = document.getElementById(id);
      const firstOption = id === "warehouse-filter" ? "Todos los almacenes" : "Selecciona un almacén";
      select.replaceChildren(new Option(firstOption, ""));
      for (const warehouse of warehouses) select.add(new Option(`${warehouse.nombre} (${warehouse.idalmacen})`, warehouse.idalmacen));
      select.disabled = false;
    }
    const groupSelect = $("#product-group");
    for (const group of groups) groupSelect.add(new Option(group.descripcion, group.idgrupo));
  } catch (error) {
    setError(`No se pudieron cargar almacenes o grupos: ${error.message}`);
  }
}

$$(".nav-item").forEach((item) => item.addEventListener("click", () => setView(item.dataset.view)));
$$("[data-go]").forEach((button) => button.addEventListener("click", () => setView(button.dataset.go)));
$("#apply-dates").addEventListener("click", () => {
  if ($("#date-from").value && $("#date-to").value && $("#date-from").value > $("#date-to").value) {
    setError("La fecha inicial debe ser anterior o igual a la fecha final.");
    return;
  }
  clearError();
  Object.keys(pageState).forEach((key) => { pageState[key] = 0; });
  if (currentView === "overview") loadOverview();
  if (currentView === "sales") loadSales();
  if (currentView === "purchasing") loadPurchasing();
  if (currentView === "inventory" && inventoryTab === "movements") loadInventory();
});
$("#sales-search").addEventListener("click", () => { pageState.sales = 0; loadSales(); });
$("#top-products-period").addEventListener("change", () => {
  showMoreProducts = false;
  loadTopProducts();
});
$("#top-products-order").addEventListener("change", () => {
  showMoreProducts = false;
  loadTopProducts();
});
$$("[data-product-ranking]").forEach((tab) => tab.addEventListener("click", () => {
  productRanking = tab.dataset.productRanking;
  showMoreProducts = false;
  $$("#view-overview [data-product-ranking]").forEach((item) => {
    const selected = item.dataset.productRanking === productRanking;
    item.classList.toggle("active", selected);
    item.setAttribute("aria-selected", String(selected));
  });
  $("#top-products-title").textContent = productRanking === "best" ? "Productos más vendidos" : "Productos menos vendidos";
  loadTopProducts();
}));
$("#top-products-more").addEventListener("click", () => {
  showMoreProducts = !showMoreProducts;
  loadTopProducts();
});
$("#inventory-search-button").addEventListener("click", () => { pageState.inventory = 0; loadInventory(); });
$("#purchasing-search").addEventListener("click", () => { pageState.purchasing = 0; loadPurchasing(); });
$("#product-search-button").addEventListener("click", () => { pageState.catalog = 0; loadCatalog(); });
$("#inventory-search").addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); pageState.inventory = 0; loadInventory(); } });
$("#product-search").addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); pageState.catalog = 0; loadCatalog(); } });
$$("[data-inventory-tab]").forEach((item) => item.addEventListener("click", () => setInventoryTab(item.dataset.inventoryTab)));
$$("[data-purchase-tab]").forEach((item) => item.addEventListener("click", () => setPurchaseTab(item.dataset.purchaseTab)));
$$("[data-export]").forEach((button) => button.addEventListener("click", () => {
  downloadCsv(button.dataset.export);
}));
$("#refresh-button").addEventListener("click", () => {
  loadStatus();
  if (currentView === "reports") return;
  setView(currentView);
});
$("#close-dialog").addEventListener("click", () => $("#detail-dialog").close());
$("#detail-dialog").addEventListener("click", (event) => {
  if (event.target === $("#detail-dialog")) $("#detail-dialog").close();
});
$("#physical-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const warehouse = $("#physical-warehouse").value;
  if (!warehouse) {
    setError("Selecciona un almacén para generar el reporte.");
    return;
  }
  const format = $("#physical-format").value;
  const type = $("#physical-type").value;
  const suffix = type === "dev" ? "-dev" : "";
  const params = new URLSearchParams({ warehouse_id: warehouse, inventory_date: $("#physical-date").value });
  window.location.assign(`/api/v1/inventory/physical-count${suffix}.${format}?${params}`);
});

const today = new Date();
const monthStart = new Date(today.getFullYear(), today.getMonth(), 1);
$("#date-from").value = localDate(monthStart);
$("#date-to").value = localDate(today);
$("#physical-date").value = localDate(today);
loadStatus();
loadReferenceData();
loadOverview();
