# =========================================================================
# Initial Schema Migration - Growth & Revenue Context Engine
# =========================================================================

"""Create initial schema with all core tables

Revision ID: 0001
Revises:
Create Date: 2026-11-19

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable UUID extension
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')

    # =========================================================================
    # 1. context_versions - Estado global versionado
    # =========================================================================
    op.create_table(
        'context_versions',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('version', sa.String(50), nullable=False),
        sa.Column('catalog', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('pricing', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('scripts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('creative_angles', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('payment_rules', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('campaign_params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('guardrails', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('changelog', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.String(100)),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_context_versions'),
        sa.UniqueConstraint('version', name='uq_context_versions_version'),
    )
    op.create_index('ix_context_versions_created_at', 'context_versions', ['created_at'])
    op.create_index('ix_context_versions_is_active', 'context_versions', ['is_active'])

    # =========================================================================
    # 2. agents - Registro de todos agentes
    # =========================================================================
    op.create_table(
        'agents',
        sa.Column('id', sa.String(100), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('version', sa.String(20), nullable=False),
        sa.Column('system_prompt', sa.Text(), nullable=False),
        sa.Column('tools', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('guardrails', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('knowledge_base', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('test_cases', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('status', sa.String(20), server_default='active', nullable=False),
        sa.Column('parent_agent_id', sa.String(100)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.String(100)),
        sa.PrimaryKeyConstraint('id', name='pk_agents'),
    )
    op.create_index('ix_agents_type', 'agents', ['type'])
    op.create_index('ix_agents_status', 'agents', ['status'])
    op.create_index('ix_agents_parent_agent_id', 'agents', ['parent_agent_id'])
    op.create_index('ix_agents_created_at', 'agents', ['created_at'])

    # =========================================================================
    # 3. leads - Leads com atribuição completa
    # =========================================================================
    op.create_table(
        'leads',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('email', sa.String(320)),
        sa.Column('phone', sa.String(20)),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('name', sa.String(200)),
        sa.Column('source', sa.String(50)),
        sa.Column('utm_source', sa.String(100)),
        sa.Column('utm_medium', sa.String(100)),
        sa.Column('utm_campaign', sa.String(200)),
        sa.Column('utm_content', sa.String(200)),
        sa.Column('utm_term', sa.String(200)),
        sa.Column('click_ids', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('context_version', sa.String(50)),
        sa.Column('attribution', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('stage', sa.String(30), server_default='new', nullable=False),
        sa.Column('score', sa.Integer(), server_default='0', nullable=False),
        sa.Column('tags', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('assigned_agent_id', sa.String(100)),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('last_activity_at', sa.TIMESTAMP(timezone=True)),
        sa.PrimaryKeyConstraint('id', name='pk_leads'),
    )
    op.create_index('ix_leads_fingerprint', 'leads', ['fingerprint'], unique=True)
    op.create_index('ix_leads_email', 'leads', ['email'])
    op.create_index('ix_leads_phone', 'leads', ['phone'])
    op.create_index('ix_leads_utm_campaign', 'leads', ['utm_campaign'])
    op.create_index('ix_leads_stage', 'leads', ['stage'])
    op.create_index('ix_leads_source', 'leads', ['source'])
    op.create_index('ix_leads_assigned_agent_id', 'leads', ['assigned_agent_id'])
    op.create_index('ix_leads_context_version', 'leads', ['context_version'])
    op.create_index('ix_leads_created_at', 'leads', ['created_at'])
    op.create_index('ix_leads_last_activity_at', 'leads', ['last_activity_at'])

    # =========================================================================
    # 4. conversations - Histórico de conversas
    # =========================================================================
    op.create_table(
        'conversations',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('lead_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('channel', sa.String(30), nullable=False),
        sa.Column('agent_id', sa.String(100), nullable=False),
        sa.Column('context_version', sa.String(50), nullable=False),
        sa.Column('messages', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('outcome', sa.String(30)),
        sa.Column('latency_ms', sa.Integer()),
        sa.Column('sentiment_score', sa.Numeric(3, 2)),
        sa.Column('tokens_used', sa.Integer()),
        sa.Column('cost_usd', sa.Numeric(10, 6)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_conversations'),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], name='fk_conversations_lead_id', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id'], name='fk_conversations_agent_id'),
    )
    op.create_index('ix_conversations_lead_id', 'conversations', ['lead_id'])
    op.create_index('ix_conversations_agent_id', 'conversations', ['agent_id'])
    op.create_index('ix_conversations_context_version', 'conversations', ['context_version'])
    op.create_index('ix_conversations_channel', 'conversations', ['channel'])
    op.create_index('ix_conversations_created_at', 'conversations', ['created_at'])
    op.create_index('ix_conversations_outcome', 'conversations', ['outcome'])

    # =========================================================================
    # 5. orders - Pedidos/Vendas
    # =========================================================================
    op.create_table(
        'orders',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('order_number', sa.String(50), nullable=False),
        sa.Column('lead_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('product_id', sa.String(100), nullable=False),
        sa.Column('product_name', sa.String(200), nullable=False),
        sa.Column('gross_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('net_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('margin', sa.Numeric(12, 2), nullable=False),
        sa.Column('currency', sa.String(3), server_default='BRL', nullable=False),
        sa.Column('status', sa.String(30), server_default='pending', nullable=False),
        sa.Column('payment_gateway', sa.String(50)),
        sa.Column('gateway_transaction_id', sa.String(200)),
        sa.Column('gateway_data', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('split_rules', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('splits', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('attribution', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('context_version', sa.String(50)),
        sa.Column('cac_estimated', sa.Numeric(12, 2)),
        sa.Column('roi', sa.Numeric(6, 2)),
        sa.Column('paid_at', sa.TIMESTAMP(timezone=True)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_orders'),
        sa.UniqueConstraint('order_number', name='uq_orders_order_number'),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], name='fk_orders_lead_id', ondelete='RESTRICT'),
    )
    op.create_index('ix_orders_lead_id', 'orders', ['lead_id'])
    op.create_index('ix_orders_product_id', 'orders', ['product_id'])
    op.create_index('ix_orders_status', 'orders', ['status'])
    op.create_index('ix_orders_payment_gateway', 'orders', ['payment_gateway'])
    op.create_index('ix_orders_paid_at', 'orders', ['paid_at'])
    op.create_index('ix_orders_context_version', 'orders', ['context_version'])
    op.create_index('ix_orders_created_at', 'orders', ['created_at'])
    op.create_index('ix_orders_gateway_transaction_id', 'orders', ['gateway_transaction_id'])

    # =========================================================================
    # 6. conversion_events - Eventos enviados para plataformas
    # =========================================================================
    op.create_table(
        'conversion_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('event_id', sa.String(100), nullable=False),
        sa.Column('order_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('platform', sa.String(30), nullable=False),
        sa.Column('event_name', sa.String(50), nullable=False),
        sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('response', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('status', sa.String(20), server_default='sent', nullable=False),
        sa.Column('deduplication_key', sa.String(200)),
        sa.Column('sent_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('delivered_at', sa.TIMESTAMP(timezone=True)),
        sa.Column('error_message', sa.Text()),
        sa.Column('retry_count', sa.Integer(), server_default='0', nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_conversion_events'),
        sa.UniqueConstraint('event_id', name='uq_conversion_events_event_id'),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], name='fk_conversion_events_order_id', ondelete='CASCADE'),
    )
    op.create_index('ix_conversion_events_order_id', 'conversion_events', ['order_id'])
    op.create_index('ix_conversion_events_platform', 'conversion_events', ['platform'])
    op.create_index('ix_conversion_events_status', 'conversion_events', ['status'])
    op.create_index('ix_conversion_events_deduplication_key', 'conversion_events', ['deduplication_key'], unique=True)
    op.create_index('ix_conversion_events_sent_at', 'conversion_events', ['sent_at'])

    # =========================================================================
    # 7. agent_executions - Auditoria execução agentes
    # =========================================================================
    op.create_table(
        'agent_executions',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('agent_id', sa.String(100), nullable=False),
        sa.Column('agent_version', sa.String(20), nullable=False),
        sa.Column('execution_type', sa.String(30)),
        sa.Column('trigger', sa.String(200)),
        sa.Column('input', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('output', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('tools_called', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('latency_ms', sa.Integer()),
        sa.Column('tokens_input', sa.Integer()),
        sa.Column('tokens_output', sa.Integer()),
        sa.Column('cost_usd', sa.Numeric(10, 6)),
        sa.Column('success', sa.Boolean()),
        sa.Column('error_message', sa.Text()),
        sa.Column('context_version', sa.String(50)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_agent_executions'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id'], name='fk_agent_executions_agent_id'),
    )
    op.create_index('ix_agent_executions_agent_id', 'agent_executions', ['agent_id'])
    op.create_index('ix_agent_executions_created_at', 'agent_executions', ['created_at'])
    op.create_index('ix_agent_executions_context_version', 'agent_executions', ['context_version'])
    op.create_index('ix_agent_executions_execution_type', 'agent_executions', ['execution_type'])
    op.create_index('ix_agent_executions_success', 'agent_executions', ['success'])

    # =========================================================================
    # 8. guardrail_violations - Violações de guardrails
    # =========================================================================
    op.create_table(
        'guardrail_violations',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('agent_id', sa.String(100)),
        sa.Column('guardrail_type', sa.String(50)),
        sa.Column('current_value', sa.Numeric(12, 4)),
        sa.Column('limit_value', sa.Numeric(12, 4)),
        sa.Column('action_taken', sa.String(50)),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_guardrail_violations'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id'], name='fk_guardrail_violations_agent_id'),
    )
    op.create_index('ix_guardrail_violations_agent_id', 'guardrail_violations', ['agent_id'])
    op.create_index('ix_guardrail_violations_guardrail_type', 'guardrail_violations', ['guardrail_type'])
    op.create_index('ix_guardrail_violations_action_taken', 'guardrail_violations', ['action_taken'])
    op.create_index('ix_guardrail_violations_created_at', 'guardrail_violations', ['created_at'])

    # =========================================================================
    # 9. business_contexts - Active context pointer (for atomic publish/rollback)
    # =========================================================================
    op.create_table(
        'business_contexts',
        sa.Column('context_version', sa.String(64), nullable=False),
        sa.Column('previous_version', sa.String(64)),
        sa.Column('valid_for_date', sa.Date(), nullable=False),
        sa.Column('status', sa.String(20), server_default='ACTIVE', nullable=False),
        sa.Column('snapshot_ads_state', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('context_payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('context_version', name='pk_business_contexts'),
    )
    op.create_index('ix_business_contexts_valid_for_date', 'business_contexts', ['valid_for_date'])
    op.create_index('ix_business_contexts_status', 'business_contexts', ['status'])

    # Active context pointer (single row table)
    op.create_table(
        'active_context_pointer',
        sa.Column('id', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('current_version', sa.String(64), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_active_context_pointer'),
    )

    # =========================================================================
    # 10. processed_webhook_events - Webhook deduplication
    # =========================================================================
    op.create_table(
        'processed_webhook_events',
        sa.Column('event_id', sa.String(100), nullable=False),
        sa.Column('source', sa.String(20), nullable=False),
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('payload_hash', sa.String(64), nullable=False),
        sa.Column('processed_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('event_id', name='pk_processed_webhook_events'),
    )
    op.create_index('ix_processed_webhook_events_source', 'processed_webhook_events', ['source'])
    op.create_index('ix_processed_webhook_events_processed_at', 'processed_webhook_events', ['processed_at'])

    # =========================================================================
    # 11. organic_publications_log - Organic content tracking
    # =========================================================================
    op.create_table(
        'organic_publications_log',
        sa.Column('publication_id', sa.String(64), nullable=False),
        sa.Column('context_version', sa.String(64), nullable=False),
        sa.Column('offer_id', sa.String(64)),
        sa.Column('mode', sa.String(20), nullable=False),
        sa.Column('channel', sa.String(64), nullable=False),
        sa.Column('community_or_topic', sa.String(255)),
        sa.Column('source_prompt_ref', sa.String(255)),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('published_text', sa.Text(), nullable=False),
        sa.Column('cta_included', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('cta_target', sa.String(512)),
        sa.Column('status', sa.String(20), server_default='PUBLISHED', nullable=False),
        sa.Column('published_at', sa.TIMESTAMP(timezone=True)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('publication_id', name='pk_organic_publications_log'),
        sa.UniqueConstraint('content_hash', name='uq_organic_publications_content_hash'),
    )
    op.create_index('ix_organic_publications_context_version', 'organic_publications_log', ['context_version'])
    op.create_index('ix_organic_publications_channel', 'organic_publications_log', ['channel'])
    op.create_index('ix_organic_publications_offer_id', 'organic_publications_log', ['offer_id'])
    op.create_index('ix_organic_publications_mode', 'organic_publications_log', ['mode'])
    op.create_index('ix_organic_publications_status', 'organic_publications_log', ['status'])
    op.create_index('ix_organic_publications_published_at', 'organic_publications_log', ['published_at'])
    op.create_index('ix_organic_publications_created_at', 'organic_publications_log', ['created_at'])

    # =========================================================================
    # 12. paid_orders - Revenue tracking (simplified for organic performance)
    # =========================================================================
    op.create_table(
        'paid_orders',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('lead_id', postgresql.UUID(as_uuid=True)),
        sa.Column('offer_id', sa.String(64)),
        sa.Column('channel', sa.String(64)),
        sa.Column('acquisition_type', sa.String(20), nullable=False),
        sa.Column('gross_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('net_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('context_version', sa.String(64)),
        sa.Column('paid_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_paid_orders'),
    )
    op.create_index('ix_paid_orders_offer_id', 'paid_orders', ['offer_id'])
    op.create_index('ix_paid_orders_channel', 'paid_orders', ['channel'])
    op.create_index('ix_paid_orders_acquisition_type', 'paid_orders', ['acquisition_type'])
    op.create_index('ix_paid_orders_status', 'paid_orders', ['status'])
    op.create_index('ix_paid_orders_paid_at', 'paid_orders', ['paid_at'])
    op.create_index('ix_paid_orders_context_version', 'paid_orders', ['context_version'])

    # =========================================================================
    # 13. organic_alert_dispatches - Anomaly alert cooldown tracking
    # =========================================================================
    op.create_table(
        'organic_alert_dispatches',
        sa.Column('alert_key', sa.String(255), nullable=False),
        sa.Column('channel', sa.String(64), nullable=False),
        sa.Column('signal', sa.String(10), nullable=False),
        sa.Column('delta_pct', sa.Numeric(6, 2)),
        sa.Column('recent_net_revenue', sa.Numeric(12, 2)),
        sa.Column('message_text', sa.Text(), nullable=False),
        sa.Column('sent_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('alert_key', name='pk_organic_alert_dispatches'),
    )

    # =========================================================================
    # 14. lead_chat_messages - Lead conversation history
    # =========================================================================
    op.create_table(
        'lead_chat_messages',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('lead_id', sa.String(128), nullable=False),
        sa.Column('channel', sa.String(32), nullable=False),
        sa.Column('role', sa.String(16), nullable=False),
        sa.Column('message_text', sa.Text(), nullable=False),
        sa.Column('context_version', sa.String(64)),
        sa.Column('offer_id', sa.String(64)),
        sa.Column('lead_stage', sa.String(32)),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_lead_chat_messages'),
        sa.CheckConstraint("role IN ('user', 'assistant')", name='ck_lead_chat_messages_role'),
    )
    op.create_index('ix_lead_chat_messages_lead_id', 'lead_chat_messages', ['lead_id'])
    op.create_index('ix_lead_chat_messages_created_at', 'lead_chat_messages', ['created_at'])
    op.create_index('ix_lead_chat_messages_context_version', 'lead_chat_messages', ['context_version'])

    # =========================================================================
    # Additional helper functions and triggers
    # =========================================================================

    # Function to update updated_at timestamp
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # Apply updated_at triggers
    for table in ['context_versions', 'agents', 'leads', 'conversations', 'orders', 'agent_executions']:
        op.execute(f"""
            CREATE TRIGGER update_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column();
        """)


def downgrade() -> None:
    # Drop triggers first
    for table in ['agent_executions', 'orders', 'conversations', 'leads', 'agents', 'context_versions']:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {table}")

    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")

    # Drop tables in reverse order
    op.drop_table('lead_chat_messages')
    op.drop_table('organic_alert_dispatches')
    op.drop_table('paid_orders')
    op.drop_table('organic_publications_log')
    op.drop_table('processed_webhook_events')
    op.drop_table('active_context_pointer')
    op.drop_table('business_contexts')
    op.drop_table('guardrail_violations')
    op.drop_table('agent_executions')
    op.drop_table('conversion_events')
    op.drop_table('orders')
    op.drop_table('conversations')
    op.drop_table('leads')
    op.drop_table('agents')
    op.drop_table('context_versions')

    # Drop extensions
    op.execute('DROP EXTENSION IF EXISTS "pgcrypto"')
    op.execute('DROP EXTENSION IF EXISTS "uuid-ossp"')