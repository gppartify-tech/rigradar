"""put the product id back into Oriental Store links

The scraper used to cut "?product_id=N" off the links of products that have no readable address, which
left each of them as https://os-jo.com/product/product. The next scrape would fix them, but a database
filled from the sample snapshot and never scraped would keep the broken links.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27 13:30:00
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # For this store, store_sku is the product id.
    op.execute(
        "UPDATE offers SET url = url || '?product_id=' || store_sku "
        "WHERE url = 'https://os-jo.com/product/product'"
    )


def downgrade() -> None:
    pass  # the cut-off links did not work, there is nothing to restore
