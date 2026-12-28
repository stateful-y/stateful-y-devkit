"""HTTP API of the shop."""

from fastapi import FastAPI

app = FastAPI()


@app.get("/orders")
def list_orders() -> list[dict]:
    """Return every order."""
    return []


@app.get("/suppliers")
def list_suppliers() -> list[dict]:
    """Return every supplier."""
    return []
