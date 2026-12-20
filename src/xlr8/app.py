from fastapi import FastAPI

from xlr8.routes import table, tables

app = FastAPI()
app.include_router(tables.router)
app.include_router(table.router)
