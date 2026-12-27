"""Send stock levels to the warehouse system."""

import logging

logger = logging.getLogger(__name__)


def sync_items(items, send):
    """Send every item with the given function and return how many were sent."""
    for item in items:
        logger.info("sending %s", item.sku)
        send(item)
    return len(items)
