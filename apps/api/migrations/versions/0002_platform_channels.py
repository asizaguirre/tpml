# =========================================================================
# Add Platform Channels Table for Organic Distribution Management
# =========================================================================

"""Add platform_channels table for managing free organic channels

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-19

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # =========================================================================
    # platform_channels - Free platforms/channels for organic distribution
    # =========================================================================
    op.create_table(
        'platform_channels',
        sa.Column('id', sa.String(32), nullable=False),
        sa.Column('platform', sa.String(30), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('url', sa.String(512), nullable=False),
        sa.Column('profile_url', sa.String(512)),
        sa.Column('link_allowed', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('daily_limit', sa.Integer(), server_default='5', nullable=False),
        sa.Column('anti_spam_notes', sa.Text()),
        sa.Column('offer_ids', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('agent_ids', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_platform_channels'),
    )

    op.create_index('ix_platform_channels_platform', 'platform_channels', ['platform'])
    op.create_index('ix_platform_channels_is_active', 'platform_channels', ['is_active'])
    op.create_index('ix_platform_channels_link_allowed', 'platform_channels', ['link_allowed'])
    op.create_index('ix_platform_channels_created_at', 'platform_channels', ['created_at'])

    # Trigger for updated_at
    op.execute("""
        CREATE TRIGGER update_platform_channels_updated_at
        BEFORE UPDATE ON platform_channels
        FOR EACH ROW
        EXECUTE FUNCTION update_updated_at_column();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS update_platform_channels_updated_at ON platform_channels")
    op.drop_table('platform_channels')