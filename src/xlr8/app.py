"""FastAPI app: API routers plus the static SPA."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from xlr8.routes import health, table, tables

app = FastAPI()
app.include_router(tables.router)
app.include_router(table.router)
app.include_router(health.router)
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
