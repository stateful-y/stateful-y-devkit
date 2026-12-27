"""Discounts applied to products."""

from pydantic import BaseModel


class Discount(BaseModel):
    """A percentage taken off the price of one product."""

    sku: str
    percent: int


def apply_discount(product, discount):
    """Return the price in cents after the discount."""
    return product.price_cents * (100 - discount.percent) // 100
