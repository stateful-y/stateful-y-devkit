"""Items held in stock."""

import warnings
from dataclasses import dataclass


@dataclass
class Item:
    """One stock keeping unit and its quantity."""

    sku: str
    quantity: int


def restock(item, amount, notify=None):
    """Return a copy of the item with the amount added."""
    if notify is not None:
        warnings.warn("notify is deprecated and has no effect", DeprecationWarning, stacklevel=2)
    return Item(item.sku, item.quantity + amount)
