"""Orders placed with suppliers."""

from dataclasses import dataclass


@dataclass
class Order:
    """A request for more units of one item."""

    sku: str
    amount: int
    supplier: str
