# Implementação Completa - Plataforma Tráfego Pago + Orgânico + Pix

## Resumo Executivo

Sistema completo de gestão de tráfego pago, aquisição orgânica e pagamentos Pix, operando **sem domínio próprio** (via localhost, túnel/preview e variáveis de ambiente).

---

## Arquivos Criados/Alterados

### 1. Infraestrutura & Docker
| Arquivo | Descrição |
|---------|-----------|
| `docker-compose.yml` | Stack completa (20 serviços) com `PIX_KEY` em 7 serviços |
| `apps/api/Dockerfile` | Multi-stage build (base, dev, builder, prod) |
| `apps/web/Dockerfile` | Next.js standalone build |
| `apps/workers/Dockerfile.worker` | Python workers multi-stage |

### 2. Backend FastAPI (`apps/api/`)
| Arquivo | Descrição |
|---------|-----------|
| `main.py` | **39KB+** - 14 grupos de endpoints incluindo: contexto, webhooks, orgânico, leads, **PIX_KEY settings**, **platform channels**, **Pix payment confirmation** |
| `migrations/versions/0001_initial_schema.py` | 14 tabelas PostgreSQL |
| `migrations/versions/0002_platform_channels.py` | Tabela `platform_channels` para canais orgânicos gratuitos |
| `pyproject.toml` | Dependências Poetry |

### 3. Frontend Next.js (`apps/web/`)
| Arquivo | Descrição |
|---------|-----------|
| `package.json` | Dependências (Next.js 14, React 18, Axios, date-fns, lucide-react) |
| `tsconfig.json` | TypeScript config com path aliases |
| `next.config.js` | Standalone output para Docker |
| `src/app/layout.tsx` + `globals.css` | Layout base com Tailwind-like CSS variables |
| `src/lib/api.ts` | Cliente Axios tipado com todos os endpoints |
| `src/components/PixKeyCard.tsx` | Card de gerenciamento PIX_KEY (GET/PUT runtime) |
| `src/components/PlatformChannelsManager.tsx` | CRUD completo de canais orgânicos |
| `src/app/settings/page.tsx` | **Página principal de configurações** unificando tudo |
| `src/app/page.tsx` | Redirect para `/settings` |

### 4. Agent Framework (`packages/agent-framework/`)
| Arquivo | Descrição |
|---------|-----------|
| `src/agent_framework/tools/linkedin_publisher.py` | **Publisher LinkedIn** com dry-run, validação de conteúdo, geração de copy orgânica, registro em `organic_publications_log` |

### 5. n8n Workflows (`infra/docker/n8n-workflows/`)
| Workflow | Descrição |
|----------|-----------|
| `pix_confirmation.json` | **Webhook `/webhook/pix-payment-confirm`** → FastAPI → Postgres CLOSED_WON → CRM → IF primeira confirmação → Mensagem pós-Pix adaptada (venda vs doação) |
| `maestro_daily.json` | **Cron 05:30 BRT** → Contexto ativo + Performance orgânica + paid_orders → Ranking comercial (sem doações) + Top canal/oferta → Telegram |
| `daily_cycle.json` | Orquestração 5 agentes (Scout → Validator → Architect → Maestro → Creative) |
| `organic_distributor.json` | Distribuição orgânica periódica |
| `engagement.json` | Respostas a menções via LLM + validação segurança |
| `anomaly_detection.json` | SPIKE/DROP a cada 2h com cooldown 24h |
| `revenue_check.json` | Validação margem/CAC a cada 4h + pause offers + revalidate context |
| `lead_attendance.json` | Atendimento consultivo com fechamento Pix |

### 6. Workers Python (`apps/workers/`)
| Worker | Função |
|--------|--------|
| `daily_cycle.py` | Orquestra ciclo diário autônomo (5 agentes) |
| `organic_distributor.py` | Publica conteúdo orgânico em canais livres |
| `engagement.py` | Processa menções e gera respostas seguras |
| `revenue_check.py` | Valida margens e aplica guardrails |

### 7. Scripts de Teste (`scripts/`)
| Script | Função |
|--------|--------|
| `test_pix_confirmation.py` | Testa fluxo completo: venda, doação, idempotência, webhook n8n, performance orgânica, settings |
| `test_maestro_ranking.py` | Simula disputa por receita e desempate por volume + valida exclusão de doações |
| `cleanup_test_data.py` | Remove dados de teste em transação + auditoria final |

---

## Endpoints Implementados

### Settings - PIX_KEY
```
GET  /v1/settings/pix              # Retorna chave ativa + source (env/runtime)
PUT  /v1/settings/pix              # Override runtime (persiste até restart)
```

### Settings - Platform Channels (Canais Orgânicos Gratuitos)
```
POST   /v1/settings/platforms                    # Criar canal
GET    /v1/settings/platforms                    # Listar (filtros: platform, is_active)
GET    /v1/settings/platforms/{id}               # Obter canal
PATCH  /v1/settings/platforms/{id}               # Atualizar
DELETE /v1/settings/platforms/{id}               # Desativar (soft delete)
GET    /v1/settings/platforms/active/for-agent   # Canais ativos para agente/oferta
```

**Campos do canal:** `platform`, `name`, `url`, `profile_url`, `saved_posts_ref_url`, `link_allowed`, `daily_limit`, `anti_spam_notes`, `offer_ids[]`, `agent_ids[]`, `is_active`, `metadata{}`

### Pagamentos - Pix Confirmation (Idempotente)
```
POST /v1/payments/pix/confirm
```
**Body:**
```json
{
  "order_id": "ord_xxx",
  "idempotency_key": "txid_xxx",
  "lead_id": "lead_xxx",
  "offer_id": "consultoria-ia-express",
  "context_version": "ctx_2026_11_19_v1",
  "publication_id": "pub_xxx",
  "channel": "LINKEDIN",
  "acquisition_type": "ORGANIC",
  "gross_amount": 350.00,
  "net_amount": 350.00,
  "pix_key_used": "b71c2638-...",
  "notes": "Comprovante conferido"
}
```
**Response:**
```json
{
  "confirmed": true,
  "idempotent_replay": false,
  "order": { "order_id": "...", "status": "PAID", "paid_at": "..." }
}
```

### Orgânico - Performance (Separação Comercial vs Doações)
```
GET /v1/organic/performance?days=7&include_donations=false
```
**Response:**
```json
{
  "commercial_summary": { "orders_count": 4, "net_revenue": 950.00 },
  "donations_summary": { "donations_count": 1, "net_amount": 100.00 },
  "total_organic_net_revenue": 1050.00,
  "include_donations_in_ranking": false,
  "top_channels": [...],
  "top_offers": [...]
}
```

---

## n8n Workflows - Detalhamento

### 1. Pix Confirmation (`pix_confirmation.json`)
**Webhook:** `POST /webhook/pix-payment-confirm`

**Fluxo (8 nós):**
1. `Webhook Confirmacao Pix` - Recebe payload
2. `Preparar Confirmacao Pix` - Normaliza + gera idempotency_key
3. `Confirmar Pix FastAPI` - POST `/v1/payments/pix/confirm`
4. `Postgres Historico CLOSED_WON` - INSERT em `lead_chat_messages` (role=system)
5. `Atualizar CRM CLOSED_WON` - PATCH no CRM com `idempotent_replay`
6. `Primeira Confirmacao Real?` - IF `idempotent_replay === false`
7. `Montar Msg Pos Pix` - **Adapta mensagem**: venda vs doação (`doacao-*`/`donation-*`)
8. `Postgres Salvar Msg Pos Pix` + `Enviar Msg Pos Pix ao Canal` - Paralelo

**Variáveis n8n necessárias:**
- `FASTAPI_BASE_URL`
- `CRM_LEAD_STAGE_URL` + `CRM_BEARER_TOKEN`
- `CHANNEL_SEND_MESSAGE_URL` + `CHANNEL_API_TOKEN`

### 2. Maestro Diário (`maestro_daily.json`)
**Cron:** `30 5 * * *` (05:30 BRT)

**Fluxo (6 nós):**
1. `Agendamento Diario` - Schedule trigger
2. `GET Contexto Ativo` + `GET Performance Organica` + `Postgres Pedidos 7d` - Paralelo
3. `Calcular Ranking e Formatar Resumo` - Code node com:
   - Filtra doações (`offer_id` starts with `doacao-`/`donation-`)
   - Ranking canais por `net_revenue` DESC, desempate `orders` DESC
   - Ranking ofertas por `net_revenue` DESC, desempate `orders` DESC
   - Formata 3 linhas: **Consultorias/Vendas**, **Doações via Pix**, **Total Líquido**
   - Top canal + Top oferta (comercial only)
   - Alertas de anomalia se houver
4. `Enviar Resumo Maestro Telegram` - POST `api.telegram.org/bot{token}/sendMessage`

**Exemplo saída:**
```
MAESTRO DIÁRIO — RESUMO FINANCEIRO (Últimos 7d)
Contexto: ctx_2026_11_19

• Receita de Consultorias/Vendas: R$ 950,00 (4 pedidos)
• Doações via Pix: R$ 100,00 (1 apoio)
• Total Líquido: R$ 1.050,00

Ranking Comercial (sem doações):
- Melhor canal: LINKEDIN — R$ 550,00 (2 vendas)
- Melhor oferta: automacao-agentes — R$ 550,00 (3 vendas)
```

---

## LinkedIn Publisher (`linkedin_publisher.py`)

**Features:**
- ✅ Modo `dry_run` (padrão) e real
- ✅ Validação de termos proibidos
- ✅ Geração de copy orgânica (4 ângulos: educational, case_study, authority, question)
- ✅ Hook forte + valor prático + CTA sutil + hashtags
- ✅ Registro em `organic_publications_log` com `channel=LINKEDIN`
- ✅ `profile_url`: `https://www.linkedin.com/in/seu-perfil/`
- ✅ `saved_posts_ref_url`: `https://www.linkedin.com/my-items/saved-posts/`
- ✅ Pix key embutida no conteúdo para fechamento direto

**Uso:**
```python
from agent_framework.tools.linkedin_publisher import publish_organic_content

result = publish_organic_content(
    offer_id="consultoria-ia-express",
    context_version="ctx_2026_11_19_v1",
    angle="educational",
    dry_run=True
)
```

---

## Separação Vendas vs Doações

**Regra:** `offer_id` iniciado por `doacao-` ou `donation-` (case-insensitive) = **doação avulsa**

| Métrica | Comercial (Padrão) | Doações | Total |
|---------|-------------------|---------|-------|
| `include_donations=false` | ✅ Ranking | ✅ Separado | ✅ Soma |
| `include_donations=true` | ✅ Ranking + Doações | ✅ No ranking | ✅ Soma |

**SQL para relatórios:**
```sql
SELECT
  channel,
  COUNT(*) FILTER (WHERE offer_id NOT ILIKE 'doacao-%' AND offer_id NOT ILIKE 'donation-%') AS commercial_orders,
  SUM(net_amount) FILTER (WHERE offer_id NOT ILIKE 'doacao-%' AND offer_id NOT ILIKE 'donation-%') AS commercial_net,
  COUNT(*) FILTER (WHERE offer_id ILIKE 'doacao-%' OR offer_id ILIKE 'donation-%') AS donations_count,
  SUM(net_amount) FILTER (WHERE offer_id ILIKE 'doacao-%' OR offer_id ILIKE 'donation-%') AS donations_net,
  SUM(net_amount) AS total_net
FROM paid_orders
WHERE status = 'PAID' AND paid_at >= NOW() - INTERVAL '7 days'
GROUP BY channel
ORDER BY commercial_net DESC;
```

---

## Como Rodar Localmente (Sem Domínio Próprio)

### 1. Pré-requisitos
```bash
# Docker + Docker Compose
docker --version
docker-compose --version
```

### 2. Variáveis de Ambiente
```bash
cp .env.example .env  # Se existir, ou crie manualmente

# Mínimo necessário:
PIX_KEY=SEU_PIX_KEY_AQUI
POSTGRES_PASSWORD=postgres
N8N_BASIC_AUTH_PASSWORD=admin
KEYCLOAK_ADMIN_PASSWORD=admin
GRAFANA_ADMIN_PASSWORD=admin
```

### 3. Subir Stack
```bash
docker-compose up -d
```

**Serviços expostos:**
| Serviço | URL | Credenciais |
|---------|-----|-------------|
| API FastAPI | http://localhost:8000 | - |
| Docs (Swagger) | http://localhost:8000/docs | - |
| n8n | http://localhost:5678 | admin / admin |
| Web (Next.js) | http://localhost:3001 | - |
| Grafana | http://localhost:3000 | admin / admin |
| Keycloak | http://localhost:8080 | admin / admin |
| PostgreSQL | localhost:5432 | postgres / postgres |

### 4. Importar Workflows n8n
1. Acesse http://localhost:5678
2. Workflows → Import → Selecione arquivos de `infra/docker/n8n-workflows/*.json`
3. Configure credenciais PostgreSQL no nó `Postgres Pedidos 7d` e `Postgres Historico CLOSED_WON`
4. Ative workflows: `Maestro Diario`, `Pix Payment Confirmation`, `Revenue Check`, `Anomaly Detection`

### 5. Configurar Variáveis n8n
Em **Settings → Variables** no n8n:
```
FASTAPI_BASE_URL=http://api:8000
TELEGRAM_BOT_TOKEN=seu_token
TELEGRAM_CHAT_ID=seu_chat_id
CRM_LEAD_STAGE_URL=https://api.seu-crm.com/leads/stage
CRM_BEARER_TOKEN=seu_token_crm
CHANNEL_SEND_MESSAGE_URL=https://api.seu-canal.com/send
CHANNEL_API_TOKEN=seu_token_canal
```

### 6. Testar Fluxo Completo

#### A. Teste Automatizado (Python)
```bash
cd scripts
pip install -r requirements.txt  # requests

# Testa Pix + Idempotência + Performance + Settings
FASTAPI_BASE_URL=http://localhost:8000 \
N8N_WEBHOOK_URL=http://localhost:5678/webhook/pix-payment-confirm \
python test_pix_confirmation.py

# Testa Ranking Maestro (disputa + desempate)
FASTAPI_BASE_URL=http://localhost:8000 \
N8N_WEBHOOK_URL=http://localhost:5678/webhook/pix-payment-confirm \
python test_maestro_ranking.py
```

#### B. Testes Manuais via curl

**Venda Comercial:**
```bash
curl -s -X POST "http://localhost:5678/webhook/pix-payment-confirm" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ord_teste_01",
    "idempotency_key": "txid_teste_001",
    "lead_id": "lead_teste_101",
    "offer_id": "consultoria-ia-express",
    "channel": "LINKEDIN",
    "gross_amount": 350.00,
    "net_amount": 350.00,
    "notes": "Teste venda comercial"
  }' | jq
```

**Doação Avulsa:**
```bash
curl -s -X POST "http://localhost:5678/webhook/pix-payment-confirm" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "don_teste_01",
    "idempotency_key": "txid_teste_don_001",
    "lead_id": "donor_teste_201",
    "offer_id": "doacao-apoio-sistema",
    "channel": "LINKEDIN",
    "gross_amount": 50.00,
    "net_amount": 50.00,
    "notes": "Doação avulsa"
  }' | jq
```

**Idempotência (reenviar mesmo payload):**
```bash
# Deve retornar "idempotent_replay": true
```

**Performance Orgânica:**
```bash
curl -s "http://localhost:8000/v1/organic/performance?days=7&include_donations=false" | jq
```

**Settings PIX_KEY:**
```bash
# GET
curl -s "http://localhost:8000/v1/settings/pix" | jq

# PUT (runtime override)
curl -s -X PUT "http://localhost:8000/v1/settings/pix" \
  -H "Content-Type: application/json" \
  -d '{"pix_key": "nova_chave_teste", "usage": "teste"}' | jq
```

**Platform Channels:**
```bash
# CREATE
curl -s -X POST "http://localhost:8000/v1/settings/platforms" \
  -H "Content-Type: application/json" \
  -d '{
    "platform": "LINKEDIN",
    "name": "Perfil Oficial",
    "url": "https://www.linkedin.com/in/seu-perfil/",
    "profile_url": "https://www.linkedin.com/in/seu-perfil/",
    "saved_posts_ref_url": "https://www.linkedin.com/my-items/saved-posts/",
    "link_allowed": true,
    "daily_limit": 5,
    "offer_ids": ["consultoria-ia-express"],
    "agent_ids": ["organic-distributor"]
  }' | jq

# LIST
curl -s "http://localhost:8000/v1/settings/platforms" | jq
```

### 7. Limpeza de Dados de Teste
```bash
cd scripts
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/growth_ops \
python cleanup_test_data.py
```

---

## Checklist de Validação Pós-Deploy

### ✅ Infraestrutura
- [ ] `docker-compose up -d` sobe todos os 20 containers healthy
- [ ] PostgreSQL aceita conexões (porta 5432)
- [ ] Redis, NATS, ClickHouse, Keycloak acessíveis
- [ ] FastAPI health check responde em `/health`
- [ ] n8n acessível em `:5678` com auth básica
- [ ] Next.js carrega em `:3001` e redireciona para `/settings`

### ✅ API Endpoints
- [ ] `GET /v1/context/active` retorna contexto válido
- [ ] `GET /v1/settings/pix` retorna chave + source="env"
- [ ] `PUT /v1/settings/pix` atualiza em runtime + warning
- [ ] `CRUD /v1/settings/platforms` funciona (create/list/get/patch/delete)
- [ ] `POST /v1/payments/pix/confirm` valida amounts + idempotência
- [ ] `GET /v1/organic/performance` separa commercial/donations/total

### ✅ n8n Workflows
- [ ] `Pix Payment Confirmation` importado e ativo
- [ ] `Maestro Diario` importado, cron 05:30, execução manual funciona
- [ ] `Revenue Check` a cada 4h ativo
- [ ] `Anomaly Detection` a cada 2h ativo
- [ ] `Daily Cycle` + `Organic Distributor` + `Engagement` ativos
- [ ] Variáveis n8n configuradas (FASTAPI_BASE_URL, tokens, etc.)

### ✅ Fluxo Pix End-to-End
- [ ] Webhook `/webhook/pix-payment-confirm` recebe POST (200 OK)
- [ ] `paid_orders` inserido com `status=PAID`, `acquisition_type=ORGANIC`
- [ ] `lead_chat_messages` registra system message + assistant message (pós-Pix)
- [ ] CRM atualizado para `CLOSED_WON` (se configurado)
- [ ] Mensagem pós-Pix enviada ao canal (se configurado)
- [ ] **Idempotência**: reenvio retorna `idempotent_replay=true` sem duplicar
- [ ] **Doação**: `offer_id=doacao-apoio-sistema` aparece em donations_summary, não no ranking

### ✅ Ranking Maestro
- [ ] Execução manual do `Maestro Diario` gera resumo correto
- [ ] 3 linhas financeiras separadas (Comercial / Doações / Total)
- [ ] Top canal e top oferta **excluem doações**
- [ ] Desempate por volume de vendas (`orders` DESC)
- [ ] Telegram recebe mensagem formatada

### ✅ Frontend Settings
- [ ] `/settings` carrega PixKeyCard + PlatformChannelsManager
- [ ] PixKeyCard mostra chave mascarada + copy + edit + warning
- [ ] PlatformChannelsManager: create/edit/delete/list funcionam
- [ ] LinkedIn profile URL e saved_posts_ref_url pré-preenchidos
- [ ] Acesso rápido para perfil e saved posts no final da página

### ✅ LinkedIn Publisher
- [ ] `python -m agent_framework.tools.linkedin_publisher --dry-run` gera copy válida
- [ ] Validação bloqueia termos proibidos
- [ ] Registro em `organic_publications_log` com channel=LINKEDIN

### ✅ Limpeza e Auditoria
- [ ] `cleanup_test_data.py` remove apenas dados de teste (prefixos test_/sim_)
- [ ] Auditoria final mostra apenas registros reais
- [ ] Resumo comercial vs doações bate com esperado

---

## Variáveis de Ambiente Principais

| Variável | Obrigatória | Padrão | Descrição |
|----------|-------------|--------|-----------|
| `PIX_KEY` | ✅ | `SEU_PIX_KEY_AQUI` | Chave Pix para recebimentos |
| `DATABASE_URL` | ✅ | `postgresql://...` | PostgreSQL connection string |
| `FASTAPI_BASE_URL` | ✅ | `http://api:8000` | URL base da API (n8n/workers) |
| `NEXT_PUBLIC_API_URL` | ✅ | `http://localhost:8000` | URL da API para frontend |
| `TELEGRAM_BOT_TOKEN` | ⚠️ | - | Bot token para alertas Maestro |
| `TELEGRAM_CHAT_ID` | ⚠️ | - | Chat ID destino alertas |
| `CRM_LEAD_STAGE_URL` | ⚠️ | - | Endpoint CRM para CLOSED_WON |
| `CRM_BEARER_TOKEN` | ⚠️ | - | Token auth CRM |
| `CHANNEL_SEND_MESSAGE_URL` | ⚠️ | - | Endpoint envio mensagem canal |
| `CHANNEL_API_TOKEN` | ⚠️ | - | Token auth canal |
| `LINKEDIN_ACCESS_TOKEN` | ⚠️ | - | Token LinkedIn API (modo real) |
| `LLM_API_KEY` | ⚠️ | - | Anthropic/OpenAI API key |
| `LLM_MODEL` | ⚠️ | `claude-3-5-sonnet` | Modelo LLM |

---

## Próximos Passos (Roadmap)

1. **Autenticação Keycloak** - Integrar login no frontend
2. **Dashboard Métricas** - Páginas para performance, leads, receita
3. **Testes E2E** - pytest + k6 para lead→sale, daily cycle, rollback
4. **CI/CD** - GitHub Actions para build/test/deploy
5. **Monitoramento** - Alertas Prometheus/Grafana para latência, erros, custos LLM
6. **Multi-tenant** - Isolamento por workspace/cliente

---

## Comandos Úteis

```bash
# Logs
docker-compose logs -f api
docker-compose logs -f n8n
docker-compose logs -f web

# Restart serviço
docker-compose restart api

# Rebuild
docker-compose build --no-cache api
docker-compose up -d api

# Acessar PostgreSQL
docker-compose exec postgres psql -U postgres -d growth_ops

# Aplicar migrações
docker-compose exec api alembic upgrade head

# Criar nova migração
docker-compose exec api alembic revision --autogenerate -m "descrição"

# Testar LinkedIn Publisher
docker-compose exec api python -m agent_framework.tools.linkedin_publisher --offer-id consultoria-ia-express --angle educational --dry-run
```