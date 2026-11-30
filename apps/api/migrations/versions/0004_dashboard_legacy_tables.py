"""Create legacy lead and conversation tables for the API dashboard.

Revision ID: 0004
Revises: 0003
"""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _create_index_if_missing(table: str, name: str, columns: list[str], unique: bool = False) -> None:
    indexes = sa.inspect(op.get_bind()).get_indexes(table)
    if not any(index["name"] == name for index in indexes):
        op.create_index(name, table, columns, unique=unique)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("legacy_leads"):
        op.create_table(
            "legacy_leads",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("lead_id", sa.String(100), nullable=True),
            sa.Column("name", sa.String(200), nullable=True),
            sa.Column("phone", sa.String(50), nullable=True),
            sa.Column("channel", sa.String(50), nullable=True),
            sa.Column("tracking_code", sa.String(100), nullable=True),
            sa.Column("status", sa.String(20), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    _create_index_if_missing("legacy_leads", "ix_legacy_leads_id", ["id"])
    _create_index_if_missing("legacy_leads", "ix_legacy_leads_lead_id", ["lead_id"], unique=True)

    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("legacy_conversations"):
        op.create_table(
            "legacy_conversations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("lead_id", sa.String(100), nullable=True),
            sa.Column("tweet_id", sa.String(100), nullable=True),
            sa.Column("author", sa.String(100), nullable=True),
            sa.Column("offer_id", sa.String(100), nullable=True),
            sa.Column("intent_product", sa.String(300), nullable=True),
            sa.Column("match_title", sa.String(300), nullable=True),
            sa.Column("affiliate_link", sa.String(500), nullable=True),
            sa.Column("recommendation_status", sa.String(30), nullable=True),
            sa.Column("response_url", sa.String(500), nullable=True),
            sa.Column("channel", sa.String(50), nullable=True),
            sa.Column("inbound", sa.Text(), nullable=True),
            sa.Column("outbound", sa.Text(), nullable=True),
            sa.Column("stage", sa.Integer(), nullable=True),
            sa.Column("tracking_code", sa.String(100), nullable=True),
            sa.Column("response_time_sec", sa.Integer(), nullable=True),
            sa.Column("responded", sa.Boolean(), server_default=sa.false(), nullable=True),
            sa.Column("responded_at", sa.DateTime(), nullable=True),
            sa.Column("x_tweet_id", sa.String(100), nullable=True),
            sa.Column("x_post_mode", sa.String(50), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    for name, columns in (
        ("ix_legacy_conversations_id", ["id"]),
        ("ix_legacy_conversations_lead_id", ["lead_id"]),
        ("ix_legacy_conversations_tweet_id", ["tweet_id"]),
        ("ix_legacy_conversations_author", ["author"]),
        ("ix_legacy_conversations_offer_id", ["offer_id"]),
        ("ix_legacy_conversations_recommendation_status", ["recommendation_status"]),
    ):
        _create_index_if_missing("legacy_conversations", name, columns)


def downgrade() -> None:
    op.drop_table("legacy_conversations")
    op.drop_table("legacy_leads")
