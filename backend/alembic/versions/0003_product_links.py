"""repair store links that lost their product number

A product without a name-based address is linked as ".../product/product?product_id=123". The
number was stripped when saving, leaving a "Product not found" page. For that store the number is
also the offer's own id there (store_sku).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27 12:00:00
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE offers SET url = url || '?product_id=' || store_sku "
        "WHERE url = 'https://os-jo.com/product/product'"
    )


def downgrade() -> None:
    pass  # the old links did not work
