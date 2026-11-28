# 🚀 Quickstart - Sistema Tráfego Pago + Orgânico (Mercado Livre Affiliate)

## Visão Geral

Este sistema automatiza toda a operação de afiliado Mercado Livre + tráfego orgânico:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         ARQUITETURA COMPLETA                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐                │
│  │  MERCADO     │     │   N8N        │     │   FASTAPI    │                │
│  │  LIVRE API   │────▶│  WORKFLOWS   │────▶│   BACKEND    │                │
│  │  (Affiliate) │     │  (8 flows)   │     │   (Postgres) │                │
│  └──────────────┘     └──────────────┘     └──────────────┘                │
│         │                    │                    │                         │
│         ▼                    ▼                    ▼                         │
│  ┌──────────────────────────────────────────────────────────────┐           │
│  │                    MONITORAMENTO                              │           │
│  │  Grafana (Dashboards) ◀── Prometheus ◀── Loki (Logs)         │           │
│  └──────────────────────────────────────────────────────────────┘           │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 🎯 Fluxo Principal (Mercado Livre Affiliate)

```
1. ML FETCHER (cron 6h)
   │
   ▼
2. Busca produtos por categoria → Filtra (preço, comissão, reputação)
   │
   ▼
3. Gera ofertas com link de afiliado (tracking_id)
   │
   ▼
4. Salva em FastAPI (tabela offers) + JSON local
   │
   ▼
5. ORGANIC WORKER (cron 30min)
   │
   ▼
6. Pega ofertas ativas + hooks vencedores
   │
   ▼
7. Gera 3 variações por oferta (Dor/Autoridade/Curiosidade)
   │
   ▼
8. Enfileira no Content Queue (Instagram/LinkedIn/TikTok)
   │
   ▼
9. ORGANIC DISTRIBUTOR (cron 4h)
   │
   ▼
10. Publica conteúdo orgânico com tracking
    │
    ▼
11. LEAD CHEGA (Webhook WhatsApp/IG/Telegram)
    │
    ▼
12. ORGANIC CLOSER (3-5 msgs) → Fecha venda
    │
    ▼
13. PIX CONFIRMATION → CRM → Postgres → Mensagem pós-venda
    │
    ▼
14. REVENUE CHECK (4h) + ANOMALY DETECTION (2h) → Alertas/OTimizações
```

## 🚀 Início Rápido

### 1. Preparar ambiente

```bash
cd /home/alam/workspace_trafego_pago

# Copiar e configurar variáveis
cp .env.example .env
# Edite .env com suas chaves reais
nano .env
```

### 2. Configurar Mercado Livre Affiliate

```bash
# Editar configuração do afiliado
nano data/mercadolivre/affiliate_config.json
```

Preencha obrigatoriamente:
- `app_id` - Seu App ID do Mercado Livre Developers
- `client_secret` - Client Secret
- `tracking_id` - Seu ID de tracking (ex: "SEU_TRACKING_ID")

### 3. Iniciar tudo

```bash
# Inicia containers, importa workflows, busca produtos iniciais
./scripts/start_system.sh start
```

### 4. Acessar interfaces

| Serviço | URL | Credenciais |
|---------|-----|-------------|
| **N8N Editor** | http://localhost:5678 | admin / admin123 |
| **FastAPI Docs** | http://localhost:8000/docs | - |
| **Grafana** | http://localhost:3000 | admin / admin123 |
| **Prometheus** | http://localhost:9090 | - |

## 📋 Workflows N8N (8 total)

Após iniciar, **ative cada workflow no N8N Editor**:

| Workflow | Trigger | Função |
|----------|---------|--------|
| `pix_confirmation` | Webhook `/webhook/pix-payment-confirm` | Confirma PIX, atualiza CRM, envia msg pós-venda |
| `maestro_daily` | Cron 05:30 BRT | Resumo financeiro diário (comercial vs doações) |
| `daily_cycle` | Cron 05:45 BRT | Scout → Validador → Arquiteto → Maestro (contexto) |
| `organic_distributor` | Cron 4h | Publica conteúdo orgânico nas redes |
| `engagement` | Webhook menções/DMs | Organic Closer (fecha leads orgânicos) |
| `revenue_check` | Cron 4h | ROAS, guardrails (pause margin<25%), atualiza hooks |
| `anomaly_detection` | Cron 2h | Detecta anomalias → Telegram/Slack/PagerDuty |
| `lead_attendance` | Webhook multi-canal | Roteia leads WhatsApp/IG/Telegram para Closer |

## 🔧 Monitoramento Diário

```bash
# Menu interativo completo
./scripts/monitor.sh

# Dashboard rápido
./scripts/monitor.sh dashboard

# Ver logs
./scripts/monitor.sh logs fastapi
./scripts/monitor.sh logs n8n
./scripts/monitor.sh logs ml-fetcher

# Buscar produtos ML agora
./scripts/monitor.sh fetch-ml

# Testar webhook PIX
./scripts/monitor.sh test-webhook
```

## 📊 Dashboards Principais (Grafana)

Acesse http://localhost:3000 → Dashboards → "Tráfego Pago + Orgânico - Overview"

**Métricas-chave:**
- Receita Total (7d)
- Comissões ML Affiliate
- Pedidos PIX Confirmados
- Leads Orgânicos Ativos
- Receita por Canal
- Top Ofertas ML
- Conversão por Hook
- Alertas Ativos

## 🔗 Webhooks para Configurar Externamente

### Mercado Livre
Não configure webhooks de vendas/comissões de afiliados com base neste exemplo: os eventos `sale_confirmed` e `commission_generated` não foram confirmados na documentação oficial consultada. Use somente notificações e eventos disponíveis para sua aplicação no painel de desenvolvedor do Mercado Livre, com um callback HTTPS público e acessível externamente; `localhost` não pode receber chamadas da plataforma.

### Gateway de Pagamento (PIX)
```
Webhook URL: http://SEU_DOMINIO:5678/webhook/pix-payment-confirm
Payload: ver pix_confirmation.json
```

### Mensageria (WhatsApp/Instagram/Telegram)
```
Webhook URL: http://SEU_DOMINIO:5678/webhook/lead-message
Eventos: message_received, message_sent
```

## 📁 Estrutura de Dados

```
/home/alam/workspace_trafego_pago/
├── data/
│   └── mercadolivre/
│       ├── affiliate_config.json      # Config ML Affiliate
│       ├── fetch_ml_products.py       # Script busca produtos
│       ├── products/                  # JSONs brutos da API ML
│       ├── offers/                    # Ofertas processadas
│       │   └── active_offers.json     # Consolidado ativo
│       ├── tracking/                  # Cliques/conversões
│       └── reports/                   # Relatórios gerados
├── logs/                              # Logs de todos os serviços
├── n8n-workflows/                     # 8 workflows JSON
├── scripts/
│   ├── start_system.sh               # Script principal
│   └── monitor.sh                    # Monitor interativo
└── monitoring/
    ├── prometheus.yml
    ├── grafana/dashboards/
    └── loki.yml
```

## 🛠️ Comandos Úteis

```bash
# Parar tudo
./scripts/start_system.sh stop

# Reiniciar
./scripts/start_system.sh restart

# Status containers
./scripts/start_system.sh status

# Buscar produtos ML manualmente
./scripts/start_system.sh fetch-ml

# Ver logs específicos
docker logs trafego-fastapi -f --tail 100
docker logs trafego-n8n -f --tail 100
docker logs trafego-ml-fetcher -f --tail 100
```

## ⚙️ Configurações Importantes

### Guardrails (revenue_check.json)
- `min_net_margin_pct: 25%` - Pausa oferta se margem < 25%
- `max_cac_payback_days: 30` - Payback máximo
- `min_ltv_cac_ratio: 3.0` - LTV/CAC mínimo

### Anomaly Detection (anomaly_detection.json)
- Cooldown: 24h por alerta
- Queda conversão >30% vs média 7d
- Spike custo >50%
- 0 vendas por 3 dias
- Margem <25%
- Preço alterado sem aprovação

### Organic Closer (engagement.json + lead_attendance.json)
- Max 5 mensagens por conversa
- Preço fixo (desconto só se pedir)
- Sem pressão artificial ("só hoje", "últimas vagas")
- SLA: WhatsApp <3min, IG <5min, Telegram <2min

## 🔐 Segurança

1. **Mude todas as senhas padrão** no `.env`
2. **Configure HTTPS** em produção (Traefik/Nginx + Let's Encrypt)
3. **Restrinja IPs** nos security groups/firewall
4. **Rotacione API keys** periodicamente
5. **Backup do Postgres** diário

## 📈 Próximos Passos para Escala

1. **Adicionar mais categorias ML** no `affiliate_config.json`
2. **Criar landing pages** para ofertas de alto ticket
3. **Implementar split de pagamento** (comissão automática)
4. **Adicionar fontes de tráfego pago** (Meta Ads, Google Ads)
5. **Integrar CRM real** (HubSpot, Pipedrive, etc.)
6. **Automatizar criação de criativos** (imagens/vídeos com IA)

## 🆘 Troubleshooting

| Problema | Solução |
|----------|---------|
| N8N não importa workflows | Verifique se N8N subiu: `docker logs trafego-n8n` |
| FastAPI 500 | Verifique logs: `docker logs trafego-fastapi` |
| ML Fetcher não busca | Confira credenciais em `affiliate_config.json` |
| Webhook não chega | Teste com `./scripts/monitor.sh test-webhook` |
| Grafana sem dados | Verifique Prometheus: http://localhost:9090/targets |

---

**Desenvolvido para operação de afiliado Mercado Livre + tráfego orgânico automatizado** 🚀