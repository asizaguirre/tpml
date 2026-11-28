# =========================================================================
# Migration 0003: Cakto Integration
# =========================================================================
"""
Cakto product synchronization and configuration tables.
Supports auto-registration of Cakto products in settings UI.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Cakto Configuration table
    op.create_table(
        'cakto_configs',
        sa.Column('id', sa.Integer(), nullable=False, primary_key=True, autoincrement=True),
        sa.Column('account_name', sa.String(255), nullable=False),
        sa.Column('api_key_encrypted', sa.Text(), nullable=False),  # encrypted at rest
        sa.Column('webhook_secret', sa.String(255), nullable=True),
        sa.Column('auto_sync_enabled', sa.Boolean(), nullable=False, default=True),
        sa.Column('sync_frequency_hours', sa.Integer(), nullable=False, default=6),
        sa.Column('last_sync_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_sync_status', sa.String(50), nullable=True),
        sa.Column('last_sync_error', sa.Text(), nullable=True),
        sa.Column('total_products_synced', sa.Integer(), nullable=False, default=0),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    op.create_index('ix_cakto_configs_account_name', 'cakto_configs', ['account_name'], unique=True)
    op.create_index('ix_cakto_configs_is_active', 'cakto_configs', ['is_active'])

    # Cakto Products table
    op.create_table(
        'cakto_products',
        sa.Column('id', sa.Integer(), nullable=False, primary_key=True, autoincrement=True),
        sa.Column('cakto_config_id', sa.Integer(), nullable=False),
        sa.Column('cakto_product_id', sa.String(255), nullable=False),
        sa.Column('name', sa.String(500), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('price', sa.Numeric(12, 2), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False, default='BRL'),
        sa.Column('product_type', sa.String(50), nullable=False),  # 'digital', 'physical', 'subscription', 'service'
        sa.Column('status', sa.String(50), nullable=False, default='active'),  # 'active', 'inactive', 'archived'
        sa.Column('commission_rate', sa.Numeric(5, 2), nullable=True),  # affiliate commission %
        sa.Column('utm_source', sa.String(100), nullable=True),
        sa.Column('utm_medium', sa.String(100), nullable=True),
        sa.Column('utm_campaign', sa.String(100), nullable=True),
        sa.Column('offer_id_mapping', sa.String(100), nullable=True),  # maps to our offer_id
        sa.Column('is_synced_to_offers', sa.Boolean(), nullable=False, default=False),
        sa.Column('synced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('raw_data', postgresql.JSONB(), nullable=True),  # full API response
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['cakto_config_id'], ['cakto_configs.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_cakto_products_cakto_config_id', 'cakto_products', ['cakto_config_id'])
    op.create_index('ix_cakto_products_cakto_product_id', 'cakto_products', ['cakto_product_id'], unique=True)
    op.create_index('ix_cakto_products_status', 'cakto_products', ['status'])
    op.create_index('ix_cakto_products_offer_id_mapping', 'cakto_products', ['offer_id_mapping'])


def downgrade() -> None:
    op.drop_table('cakto_products')
    op.drop_table('cakto_configs')