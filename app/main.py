from pathlib import Path

from fastapi import FastAPI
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
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)

app.include_router(service.router)
app.include_router(incoming_posts.router)
app.include_router(sales.router)
app.include_router(catalog.router)
app.include_router(inventory.router)
app.include_router(physical_inventory.router)
app.include_router(purchasing.router)
