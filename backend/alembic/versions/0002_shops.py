"""user shops (+ correct the memory type of boards whose shop title was wrong)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'shops',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=60), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('city', sa.String(length=40), nullable=True),
        sa.Column('address', sa.String(length=200), nullable=True),
        sa.Column('phone', sa.String(length=30), nullable=True),
        sa.Column('website', sa.String(length=300), nullable=True),
        sa.Column('logo_url', sa.String(length=500), nullable=True),
        sa.Column('cover_url', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('owner_id'),
    )
    op.create_index(op.f('ix_shops_slug'), 'shops', ['slug'], unique=True)
    op.create_index(op.f('ix_shops_created_at'), 'shops', ['created_at'], unique=False)
    op.add_column('listings', sa.Column('shop_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_listings_shop_id'), 'listings', ['shop_id'], unique=False)
    op.create_foreign_key('listings_shop_id_fkey', 'listings', 'shops', ['shop_id'], ['id'], ondelete='SET NULL')

    # These sockets take one kind of memory only, whatever the store wrote in the title.
    for sockets, right in ((('AM5', 'LGA1851'), 'DDR5'), (('AM4', 'LGA1200', 'LGA1151'), 'DDR4')):
        names = ', '.join(f"'{s}'" for s in sockets)
        op.execute(f"""
            UPDATE products
               SET specs = jsonb_set(specs, '{{memory_type}}', '"{right}"')
                           || jsonb_build_object('_flags', coalesce(specs->'_flags', '[]'::jsonb) - 'ddr4')
             WHERE category = 'motherboard' AND specs->>'socket' IN ({names})
               AND (specs->>'memory_type' IS DISTINCT FROM '{right}' OR specs->'_flags' ? 'ddr4')
        """)


def downgrade() -> None:
    op.drop_constraint('listings_shop_id_fkey', 'listings', type_='foreignkey')
    op.drop_index(op.f('ix_listings_shop_id'), table_name='listings')
    op.drop_column('listings', 'shop_id')
    op.drop_table('shops')
