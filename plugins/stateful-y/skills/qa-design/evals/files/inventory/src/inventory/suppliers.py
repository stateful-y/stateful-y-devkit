"""Suppliers and their delivery times."""

from typing import NamedTuple


class Supplier(NamedTuple):
    """A supplier and the days it takes to deliver."""

    name: str
    lead_days: int


def fastest(suppliers):
    """Return the supplier with the shortest delivery time."""
    return min(suppliers, key=lambda supplier: supplier.lead_days)
