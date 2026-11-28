-- Inicialização do banco de dados
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Índices adicionais para performance
CREATE INDEX IF NOT EXISTS idx_payment_history_created_at ON payment_history(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payment_history_offer_channel ON payment_history(offer_id, channel);
CREATE INDEX IF NOT EXISTS idx_leads_channel_status ON leads(channel, status);
CREATE INDEX IF NOT EXISTS idx_conversations_lead_created ON conversations(lead_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_content_queue_status_priority ON content_queue(status, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_alerts_unacked ON alerts(acknowledged, created_at DESC) WHERE acknowledged = false;

-- View para relatórios rápidos
CREATE OR REPLACE VIEW v_daily_revenue AS
SELECT
    DATE(created_at) as day,
    COUNT(*) as total_orders,
    SUM(net_amount) as total_revenue,
    SUM(CASE WHEN offer_id LIKE 'doacao-%' OR offer_id LIKE 'donation-%' THEN net_amount ELSE 0 END) as donation_revenue,
    SUM(CASE WHEN offer_id NOT LIKE 'doacao-%' AND offer_id NOT LIKE 'donation-%' THEN net_amount ELSE 0 END) as commercial_revenue
FROM payment_history
GROUP BY DATE(created_at)
ORDER BY day DESC;

CREATE OR REPLACE VIEW v_channel_performance AS
SELECT
    channel,
    COUNT(*) as orders,
    SUM(net_amount) as revenue,
    AVG(net_amount) as avg_ticket,
    COUNT(DISTINCT offer_id) as unique_offers
FROM payment_history
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY channel
ORDER BY revenue DESC;

CREATE OR REPLACE VIEW v_offer_performance AS
SELECT
    offer_id,
    COUNT(*) as orders,
    SUM(net_amount) as revenue,
    AVG(net_amount) as avg_ticket,
    MAX(created_at) as last_sale
FROM payment_history
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY offer_id
ORDER BY revenue DESC;
