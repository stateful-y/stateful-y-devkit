"""Products for sale."""

from dataclasses import dataclass


@dataclass
class Product:
    """A product and its base price in cents."""

    sku: str
    price_cents: int
