"""Price changes over time."""

from dataclasses import dataclass


@dataclass
class PriceChange:
    """A new price for a product from a given day."""

    sku: str
    price_cents: int
    day: str
