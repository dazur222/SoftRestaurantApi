from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .routers import (
    catalog,
    incoming_posts,
    inventory,
    physical_inventory,
    purchasing,
    sales,
    service,
)

app = FastAPI(
    title="SoftRestaurant Read-Only API",
    description=(
        "Read-only sales, catalog, inventory, and purchasing endpoints for "
        "SoftRestaurant. Endpoints are publicly accessible."
    ),
    version="1.0.0",
)
static_directory = Path(__file__).parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=static_directory),
    name="static",
)


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(
        static_directory / "dashboard.html",
        headers={"Cache-Control": "no-store"},
    )

app.include_router(service.router)
app.include_router(incoming_posts.router)
app.include_router(sales.router)
app.include_router(catalog.router)
app.include_router(inventory.router)
app.include_router(physical_inventory.router)
app.include_router(purchasing.router)
