# SoftRestaurantApi

<<<<<<< HEAD
HTTP API for the SoftRestaurant SQL Server database, with a JSON receiver for
incoming ERP/PMS integration posts. The database endpoints are read-only and
were selected after inspecting the live schema and confirming the relationships
between populated sales, catalog, inventory, and purchasing tables. The API
never accepts or executes caller-supplied SQL and does not expose arbitrary
table browsing.

## Application structure

The project remains a single FastAPI application, with `app.main:app` as its
entry point. Database connection and serialization helpers live in
`app/database.py`; typed query-result models are in `app/models.py`; and
parameterized SQL is grouped into domain methods under `app/repositories/`.
Endpoint modules in `app/routers/` validate requests and delegate data access
to those repositories. Physical-count Excel/PDF presentation remains in
`app/routers/physical_inventory.py`.
=======
Read-only HTTP API and browser dashboard for the SoftRestaurant SQL Server
database. The endpoints below were selected after inspecting the live schema
and confirming the relationships between populated sales, catalog, inventory,
and purchasing tables. All endpoints are public and read-only. The API never
accepts or executes caller-supplied SQL and does not expose arbitrary table
browsing.

Open `/dashboard` for a responsive GUI with sales charts and ticket details,
inventory balances and movements, purchasing records, product search, CSV
exports, and downloadable physical-count sheets in Excel or PDF.
>>>>>>> afab0168220016798d38e501b7e55294b6f0ee1e

## Endpoints

Interactive OpenAPI documentation is available at `/docs`.

| Method and path | Access | Description |
| --- | --- | --- |
| `GET /dashboard` | Public | Browser dashboard for sales, inventory, purchasing, catalog, and report downloads. |
| `GET /static/{path}` | Public | Dashboard stylesheet and JavaScript assets. |
| `GET /health` | Public | Liveness check. Does not connect to SQL Server. |
| `POST /api/v1/integrations/softrestaurant` | Public | Accepts a SoftRestaurant ERP sales post and streams it to connected viewers. |
| `GET /api/v1/integrations/softrestaurant/stream` | Public | Server-sent event stream for connected incoming-post viewers. |
| `GET /integration/incoming` | Public | GUI showing posts live while connected; messages are not saved. |
| `GET /api/v1/status` | Public | Runs `SELECT 1` to verify database connectivity. |
| `GET /api/v1/sales` | Public | Paginated check headers; filter by date range, paid status, and cancellation status. |
| `GET /api/v1/sales/summary` | Public | Daily total, active, paid, and cancelled check counts and non-cancelled totals. |
| `GET /api/v1/sales/products` | Public | Ranks products sold on non-cancelled checks by quantity or sales amount. |
| `GET /api/v1/sales/{folio}` | Public | One check with product lines and payment-method amounts. |
| `GET /api/v1/catalog/groups` | Public | Product groups and product counts. |
| `GET /api/v1/catalog/products` | Public | Search products by text, group, and sales channel; suspended products are excluded by default. |
| `GET /api/v1/reference/payment-methods` | Public | Visible payment-method names and safe behavior flags. |
| `GET /api/v1/inventory/warehouses` | Public | Warehouse identifiers, names, and types. |
| `GET /api/v1/inventory/groups` | Public | All ingredient-group identifiers and descriptions. |
| `GET /api/v1/inventory/ingredients` | Public | All ingredient catalog entries, including items without stock. |
| `GET /api/v1/inventory/presentations` | Public | Ingredient presentations, including linked ingredient name, unit, and yield. |
| `GET /api/v1/inventory/stock` | Public | Current ingredient balances by warehouse and ingredient. |
| `GET /api/v1/inventory/stock/ingredients` | Public | One aggregated stock row per ingredient across warehouses. |
| `GET /api/v1/inventory/stock/ingredients/{item_id}/warehouses` | Public | Warehouse-level stock detail for one ingredient. |
| `GET /api/v1/inventory/stock-targets` | Public | Configured minimum, ideal, and maximum stock levels. |
| `GET /api/v1/inventory/movements` | Public | Dated inventory movements with sale, purchase, and concept references. |
| `GET /api/v1/inventory/warehouse-movements` | Public | Warehouse movements, including ingredient presentation information. |
| `GET /inventory/physical-count` | Public | GUI to select a warehouse and download a physical inventory sheet. |
| `GET /api/v1/inventory/physical-count.xlsx` | Public | Excel count sheet with ingredients moved since the selected warehouse's last inventory. |
| `GET /api/v1/inventory/physical-count-dev.xlsx` | Public | Development Excel count sheet with post-inventory movement items and system balances. |
| `GET /api/v1/inventory/physical-count.pdf` | Public | Printable PDF count sheet with post-inventory movement items. |
| `GET /api/v1/inventory/physical-count-dev.pdf` | Public | Printable development PDF with post-inventory movement items and system balances. |
| `GET /api/v1/suppliers` | Public | Supplier identifiers and names; excludes contact and banking fields. |
| `GET /api/v1/purchases` | Public | Paginated applied purchase headers. |
| `GET /api/v1/purchases/{purchase_id}` | Public | One applied purchase with ingredient/warehouse lines. |
| `GET /api/v1/purchases/orders` | Public | Paginated purchase-order headers. |
| `GET /api/v1/purchases/orders/{order_id}` | Public | One purchase order with ingredient/warehouse lines. |

### Request parameters and responses

* Sales accept optional `from_date` and `to_date` (`YYYY-MM-DD`, inclusive),
  `paid`, and `cancelled`; they default to all statuses and dates. Sales can be
  ordered by `date`, `total`, or `folio`, with `direction=asc|desc` (defaults
  to `date` descending).
* The daily sales summary accepts the same date range and a `limit` from 1 to
  366 (default 90).
* The sold-products ranking accepts the same date range, `order_by=quantity|revenue`
  (defaults to quantity), `direction=asc|desc` (defaults to descending), and a
  `limit` from 1 to 20 (default 10). Cancelled checks and products with no net
  positive quantity are excluded.
* Product search accepts `search`, `group_id`, `available_for`, and
  `include_suspended` (defaults to `false`). Valid channel values: `quick`,
  `delivery`, `dine_in`, `cedis`, `online_menu`, `kiosk`.
  Results include `receta_detalle` with each ingredient's quantity, unit cost,
  and extended cost, plus `precio`, `costo_receta`, `ganancia` (price minus
  recipe cost), and `price_cost_ratio` (sale price divided by total recipe
  cost). Gain is null when the selling price or a complete recipe cost is
  unavailable; the ratio is null without a usable price and positive cost.
* Inventory endpoints accept `warehouse_id` and/or exact `item_id` filters.
  Stock summary and movement endpoints also accept `search` to match
  ingredient IDs or names; movement endpoints accept `from_date` and `to_date`.
* The physical inventory page lets you select a warehouse and inventory date.
  Its Excel download groups ingredients alphabetically by group name, shows
  each group ID and name, and includes an empty `EXISTENCIA` column for manual
  counting. Ingredients appear only when marked as inventariable and have a
  movement in `movsinv` or `movtosalmacen` after the latest non-cancelled
  physical inventory on or before the selected date, and on or before that
  date. If no earlier physical inventory exists, all movements through the
  selected date are included. The separate DEV download also shows the current
  warehouse balance from `acumuladoinsumos.existencia`. Both standard and DEV
  formats can also be downloaded as PDF.
* The ingredient catalog accepts `search` to match ingredient IDs or
  descriptions; it uses the standard `limit` and `offset` pagination.
* Ingredient presentations accept `search` to match presentation IDs or names
  and `item_id` to filter by ingredient; use `limit` and `offset` for the full
  paginated list.
* Purchase and order lists accept `from_date`, `to_date`, `supplier_id`, and
  `cancelled`.
* Supplier search accepts `search`.
* Paginated endpoints accept `limit` (default 100, maximum 500) and `offset`
  (default 0). List responses contain `items`, `total`, `limit`, `offset`, and
  `has_more`.
* Monetary and other SQL decimal values are serialized as strings to preserve
  their exact precision. Datetimes use ISO 8601 strings.

Database endpoints return `503` if the database is not configured or cannot be
reached. A missing sale, purchase, or purchase order returns `404`. Invalid
date ranges and pagination values return `422`.

**Public access warning:** anyone who can reach the Caddy hostname can query
these endpoints without credentials. The incoming-post endpoint also accepts
unauthenticated writes, and the monitoring page displays incoming payloads to
connected viewers. Use only on a network/hostname where this access is
intended. Restrict inbound traffic at the firewall or network edge if the data
should only be available to selected clients.

The [SoftRestaurant ERP/PMS integration article](https://softrestaurant.zohodesk.com/portal/es/kb/articles/m%C3%B3dulo-de-integraci%C3%B3n-erp-y-psm)
describes ERP sales posts as JSON with top-level `IdEmpresa` and `Ventas`
fields. The receiver accepts valid UTF-8 JSON with
`Content-Type: application/json` (or an `application/*+json` type), and limits
the request body to 1 MiB. It streams each valid payload to monitoring pages
that are connected when it arrives and returns `200 OK` with the UTC receive
time. Posts are not saved; viewers that are disconnected when a post arrives
will not see it later. The receiver does not process the sale or return
ERP-specific business results.

This receiver covers the ERP sales POST flow only. The article describes PMS
operations (`GetRoom`, `PMSEnvios`, and `PMSCancelacion`) as services called by
SoftRestaurant; those PMS services are not implemented here.

Example receiver request:

```sh
curl -X POST "https://odootest.opik.net/api/v1/integrations/softrestaurant" \
  -H "Content-Type: application/json" \
  -d '{"IdEmpresa":"SR10.002MX12345","Ventas":[{"NumeroOrden":"51795","Almacen":"2","Conceptos":[{"IdProducto":"01005","Cantidad":1}],"Pagos":[{"FormaPago":"Efectivo","Importe":120}]}]}'
```

### Database coverage

The API uses `cheques`, `cheqdet`, and `chequespagos` for sales; `productos`
and `grupos` for the catalog; `acumuladoinsumos`, `stockinsumos`, and the two
inventory-movement tables for stock; and `compras`/`comprasmovtos` plus
`ordenescompra`/`ordenescompramov` for purchasing. The check header/detail and
payment relationships were validated against the database, as were purchase
header/detail joins.

At schema inspection time, customers, reservations, and invoices had no
records, and the product price-list tables had no records, so there are no
endpoints for those currently empty areas. Some stock-target presentation IDs
do not resolve to a presentation row; those IDs are returned without a
presentation label. The `meseros` and `empresas` tables
contain credential-like columns; the API does not expose those tables or their
credentials. Reinspect the schema and data before adding additional endpoint
families.

Example request:

```sh
curl "https://odootest.opik.net/api/v1/sales?from_date=2026-12-01&to_date=2026-12-13&paid=true&limit=25"
```

## Configuration

1. Copy `.env.example` to `.env`.
2. `DB_USER` defaults to the supplied read-only account name in
   `.env.example`; set `DB_PASSWORD` to the provided SQL Server password in
   the local `.env`. Do not commit `.env`. Copy the password into the
   deployment host's `.env` separately because credentials are never stored in
   the repository.
3. Keep `DB_SERVER` as `100.94.149.86\SOFTRESTAURANT` and `DB_NAME` as
   `softrestaurant12` unless the database address changes. The connection uses
   the named SQL Server instance's port discovery (no port is hard-coded).
The SQL Server connection uses ODBC Driver 18 with encryption enabled and
`TrustServerCertificate=yes` to accommodate a SQL Server without a publicly
trusted certificate. This encrypts the connection but does not validate the
server certificate. Prefer installing a trusted SQL Server certificate and
changing the connection option to `TrustServerCertificate=no` where possible.

## Run on Ubuntu for development

Install Microsoft ODBC Driver 18 and the unixODBC development/runtime
dependencies for your Ubuntu version, then:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env with database credentials.
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API host must be able to reach the SQL Server instance at the configured
address. The named instance must have TCP/IP and remote connections enabled.
If SQL Server Browser is used for named-instance port discovery, the host must
also be able to reach UDP 1434 and the instance's selected TCP port.

## Deploy on Windows 11 behind Caddy

Install Python 3.10 or newer and Microsoft ODBC Driver 18 for SQL Server on
the Windows host. From PowerShell in this project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and configure database credentials.
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep the API process running (for example, with a service manager or a
supervised scheduled task). Binding to `127.0.0.1` keeps port 8000 local; only
Caddy should be exposed to the internet. Configure the Windows host to reach
the SQL Server address, and permit inbound ports 80 and 443 to Caddy. If
SQL Server Browser resolves the named instance, allow the required UDP 1434
and SQL Server instance TCP traffic between the API host and database.

Use the repository's [Caddyfile](./Caddyfile) as the site configuration (or
copy its site block into the active Caddy config). Its dashboard and `/api`
matchers are handled before the catch-all: the dashboard, its static assets,
API endpoints, docs, and health checks go to FastAPI on port 8000, while all
other paths go to Odoo on port 8069. Caddy preserves the request path; it does
not strip or redirect the API route.

Configure Dynu (or the DNS provider for `odootest.opik.net`) to keep the
hostname pointed at the Windows host's public IP. Caddy needs the hostname to
resolve to that host and inbound HTTP/HTTPS connectivity for automatic TLS.
If Dynu manages a different hostname, configure the appropriate DNS record so
`odootest.opik.net` resolves to the same endpoint.

After startup, verify:

```text
https://odootest.opik.net/health
https://odootest.opik.net/docs
https://odootest.opik.net/api/v1/status
```
