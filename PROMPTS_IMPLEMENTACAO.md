# Prompts de Implementação - Plataforma de Tráfego Pago Multi-Canal

> **Como usar:** Cada seção abaixo é um prompt independente. Copie e cole no Claude Code (ou seu agente preferido) para gerar o código/arquitetura específica. Execute na ordem sugerida.

---

## FASE 1: FUNDAÇÃO (Semanas 1-3)

### Prompt 1.1 - Infraestrutura Base (Terraform + Kubernetes)

```
Atue como um Engenheiro de Plataforma Sênior especializado em IaC e Kubernetes.
Crie a infraestrutura completa como código para a plataforma de tráfego pago.

REQUISITOS:
- Cloud: AWS (sa-east-1 primário, us-east-1 DR)
- Kubernetes: EKS managed node groups + Fargate para workloads serverless
- Databases: RDS PostgreSQL 16 (Multi-AZ), ElastiCache Redis Cluster, MSK Kafka
- Analytics: ClickHouse no EKS (Altinity operator) ou Amazon Athena + S3
- Networking: VPC multi-AZ, Private subnets, NAT Gateway, ALB, CloudFront
- Security: AWS KMS, Secrets Manager, IAM least privilege, VPC endpoints
- Observability: AMP (Prometheus), AMG (Grafana), X-Ray, CloudWatch

ENTREGÁVEIS:
1. Estrutura de pastas Terraform modular (modules/, environments/, live/)
2. Módulos reutilizáveis: vpc, eks, rds, elasticache, msk, clickhouse, alb, iam, kms
3. Environments: dev, staging, prod com workspaces/backends separados
4. Helm charts para: nginx-ingress, cert-manager, external-dns, keda, argocd
5. ArgoCD ApplicationSet para GitOps multi-ambiente
6. Scripts de bootstrap (setup-backend.sh, bootstrap-argocd.sh)
7. Documentação de deploy e disaster recovery

CONSTRAINTS:
- Terraform 1.6+, HCL idiomatic, pre-commit hooks (tfsec, tflint, checkov)
- K8s 1.28+, EKS managed addons onde possível
- Cost estimation com Infracost nos PRs
- Drift detection automatizado
- Backups PITR (RDS), Velero (K8s), ClickHouse S3 backups
```

---

### Prompt 1.2 - API Core (FastAPI + PostgreSQL + Redis)

```
Atue como um Arquiteto de Backend Python especialista em FastAPI, SQLAlchemy 2.0 e async patterns.
Crie a API Core da plataforma seguindo Clean Architecture + Domain-Driven Design.

STACK:
- Python 3.11+, FastAPI 0.109+, SQLAlchemy 2.0 (async), Pydantic v2
- PostgreSQL 16 (asyncpg), Redis (redis-py async), NATS (nats-py)
- Auth: JWT (PyJWT) + OAuth2/OIDC (Keycloak integration)
- Validation: Pydantic + SQLModel, Migrations: Alembic
- Testing: pytest + pytest-asyncio + httpx + factory_boy
- Docs: OpenAPI 3.1 auto-generated, Scalar/Redoc

MÓDULOS OBRIGATÓRIOS:
1. **Auth & RBAC**: Login, refresh, MFA, roles (admin, manager, agent, viewer), permissions granular
2. **Leads & Attribution**: CRUD leads, UTM capture, click IDs (gclid, fbclid, ttclid, li_fat_id, msclkid), fingerprinting, first/last touch
3. **Offers & Catalog**: Products, offers, pricing, margins, payment rules, status lifecycle
4. **Orders & Payments**: Orders, transactions, splits, commissions, refunds, chargebacks, webhooks
5. **Context Versioning**: Daily business context (immutable snapshots), atomic pointer, rollback
6. **Agents Registry**: Agent specs, versions, sandbox testing, deployment status
7. **Campaigns & Ads Sync**: Platform configs, budgets, creatives, UTMs, sync status
8. **Analytics Events**: High-throughput ingestion (NATS → ClickHouse), deduplication
9. **Webhooks**: Payment gateways, ads platforms, agent events - HMAC validation, idempotency
10. **Guardrails Engine**: Hard limits enforcement, audit trail, alerting

PADRÕES ARQUITETURAIS:
- Repository pattern + Unit of Work para DB
- Domain events para side effects (NATS publishing)
- CQRS leve: Commands (write) vs Queries (read replicas)
- Middleware: Request ID, correlation ID, structured logging, rate limiting, metrics
- Error handling: RFC 9457 Problem Details, custom exceptions, global handler
- Dependency injection: FastAPI Depends + lifespan para conexões pool

ENTREGÁVEIS:
- Estrutura de pastas: app/{domain,application,infrastructure,presentation}
- Dockerfile multi-stage (builder, runtime, test)
- docker-compose.yml para dev local (PostgreSQL, Redis, NATS, ClickHouse, Keycloak)
- Alembic migrations iniciais (todas as tabelas do ARCHITECTURE.md)
- Pytest config + fixtures + 80% coverage mínimo
- Pre-commit: ruff, mypy, bandit, pytest
- Makefile com comandos: dev, test, lint, migrate, build, docker-up
```

---

### Prompt 1.3 - Payment Orchestrator (Multi-Gateway)

```
Atue como um Engenheiro de Pagamentos especialista em integrações multi-gateway (Brasil + Global).
Crie o Payment Orchestrator - camada única que abstrai Stripe, Mercado Pago, Asaas, PagSeguro, PayPal.

REQUISITOS FUNCIONAIS:
1. **Unified Interface**: create_checkout, create_subscription, refund, cancel, get_status
2. **Brazil-First**: PIX (QR code + copia-e-cola), Boleto, Cartão (3DS), Split de recebimento
3. **Gateway Router**: Seleção automática por: moeda, país, valor, método, risco, custo
4. **Idempotency**: Chaves idempotentes em todas operações (gateway + interno)
5. **Webhook Handler**: Normalização de eventos (payment_confirmed, failed, overdue, refunded, disputed)
6. **Split & Commission**: Regras configuráveis por produto/oferta (afiliado, closer, setter, plataforma, imposto)
7. **Retry & Recovery**: PIX expirado → novo código, Boleto → reenvio, Cartão recusado → retry smart (3x)
8. **Fallback**: Gateway primário falha → secundário automático (< 5s)
9. **Reconciliation**: Job diário conciliação gateway vs banco de dados vs contabilidade

STACK:
- Python 3.11+, httpx (async), Pydantic v2 para schemas por gateway
- Adapter pattern: BaseGatewayAdapter → StripeAdapter, MercadoPagoAdapter, AsaasAdapter, etc.
- Circuit breaker (pybreaker) + Retry (tenacity) por adapter
- Webhooks: HMAC validation por gateway, deduplicação por event_id
- Celery + Redis para jobs assíncronos (retry, reconciliation, webhook processing)

GATEWAYS PRIORITÁRIOS:
1. **Asaas** (PIX, Boleto, Cartão, Split nativo, White-label)
2. **Mercado Pago** (PIX, Cartão, Mercado Crédito, Split)
3. **Stripe** (Global, Cartão, Link, Billing, Tax)
4. **PagSeguro** (PIX, Boleto, Cartão, Recorrência)
5. **PayPal** (Internacional, Checkout, Vault)

ENTREGÁVEIS:
- payment_orchestrator/ package com adapters, router, webhooks, splits, reconciliation
- Configuração por gateway (credentials, webhooks URLs, sandbox/prod)
- Testes de contrato (contract tests) para cada adapter
- Dashboard de status gateways (health, latency, error rate, volume)
- Runbook de incidentes (gateway down, webhook falhando, split incorreto)
```

---

### Prompt 1.4 - Attribution & CAPI Pipeline

```
Atue como um Engenheiro de Dados especialista em atribuição de marketing, CAPI (Conversions API) e deduplicação.
Crie o pipeline completo de atribuição server-side para Google, Meta, TikTok, LinkedIn, Microsoft.

ARQUITETURA:
```
Event Sources (CRM, Payments, Agents) 
    → Normalizer (Schema Validation) 
    → Enricher (+ Margin, LTV, Attribution) 
    → Deduplication Engine (Event ID + User Hash + Time Window) 
    → Platform Router (Per-platform Payload Builder) 
    → Platform Adapters (Google, Meta, TikTok, LinkedIn, DSP) 
    → Observability (Metrics, Alerts, Audit Trail)
```

COMPONENTES OBRIGATÓRIOS:

1. **UTM Capture Middleware** (Edge + Server):
   - Extração UTMs obrigatórios (source, medium, campaign) + recomendados (content, term)
   - Captura Click IDs: gclid, fbclid, ttclid, li_fat_id, msclkid, twclid, pin_id, epik, dclid
   - Cookie first-party (1 ano) + Session backup + Fingerprinting
   - Persistência no Lead (CRM) com upsert por fingerprint/email/phone

2. **Deduplication Engine**:
   - Chave: event_name + user_hash + product_id + event_time (janela 7 dias)
   - Redis SETEX com TTL 7 dias
   - Idempotency key por platform: context_version + platform + entity_id

3. **Platform Adapters** (Payloads oficiais):
   - **Google Ads**: Enhanced Conversions (hashed PII), Offline Conversions, gclid
   - **Meta CAPI**: Events API v22+, Advanced Matching (EM, PH, FN, LN, CT, ZP), fbc/fbp, event_id
   - **TikTok**: Events API (Web + Offline), ttclid, Advanced Matching
   - **LinkedIn**: Conversion API, li_fat_id
   - **Microsoft/Bing**: UET + Offline Conversions, msclkid
   - **DSPs**: Amazon DSP, Criteo, DV360 - APIs específicas

4. **Revenue Attribution** (Pós-pagamento):
   - Evento purchase com revenue REAL (não estimado) + margin + cac_estimated + roi
   - Atualização métricas agregadas por campanha/canal em tempo real
   - Alertas se margem < guardrail

5. **Schema Validation** (Pydantic v2):
   - Schemas por plataforma + versão
   - Validação estrita antes de envio
   - Dead letter queue para falhas

ENTREGÁVEIS:
- attribution/ package: capture, deduplication, enricher, router, adapters
- Schemas JSON/Pydantic para cada plataforma (versionados)
- Testes de integração com sandbox de cada plataforma
- Dashboard: events sent/delivered/failed/deduplicated por plataforma
- Alertas: failure rate > 1%, latency > 5s, deduplication rate anômalo
```

---

## FASE 2: AGENTES CORE (Semanas 4-7)

### Prompt 2.1 - Agent Framework (LangGraph + Context Versioning)

```
Atue como um Arquiteto de Agentes IA especialista em LangGraph, multi-agent systems e human-in-the-loop.
Crie o framework base para todos os agentes da plataforma.

REQUISITOS:
1. **BaseAgent Class**: Abstração comum (LLM gateway, tools, memory, context, guardrails)
2. **Context Versioning**: Injeção de context_version imutável no system prompt
3. **Tool Registry**: Tools tipadas (Pydantic), com permissões por agente, rate limiting
4. **State Management**: LangGraph StateGraph com checkpointer (PostgreSQL/Redis)
5. **Human-in-the-loop**: Interrupt/Resume para aprovações, escalações
6. **Streaming**: Token streaming + tool call streaming para UX real-time
7. **Observability**: LangSmith tracing + custom metrics (latency, tokens, cost, success)
8. **Sandbox Testing**: Execução isolada com fixtures, validação de output_schema
9. **Version Control**: Agent specs versionados no Git + Registry no DB
10. **Guardrails Integration**: Pre/post execution checks (price, budget, margin, claims)

AGENTES BASE PARA IMPLEMENTAR:
1. **CloserAgent** (WhatsApp/Chat) - Venda consultiva, objeções, fechamento
2. **SetterAgent** (Instagram/DM) - Qualificação, agendamento, lead magnet
3. **MediaBuyerAgent** - Ajuste lances, orçamento, pausar/ativar, criativos
4. **CreativeAgent** - Copy, image prompts, video scripts, angles por canal
5. **SupportAgent** - Pós-venda, reembolso, técnico, upsell
6. **ScoutAgent** - Daily: trends, search volume, ad intel, marketplace
7. **ValidatorAgent** - Daily: margem, CAC, demanda, LTV, guardrails
8. **ArchitectAgent** - Daily: cria novos agentes via template + sandbox
9. **MaestroAgent** - Daily: atualiza contexto global versionado

TOOLS PADRÃO:
- crm: create_lead, update_lead, add_tags, get_deal, move_stage
- payments: create_checkout, get_status, refund, send_payment_link
- ads: get_metrics, update_budget, pause_campaign, create_creative
- analytics: query_metrics, get_attribution, get_roi
- communication: send_whatsapp, send_email, schedule_followup
- knowledge: search_docs, get_product_info, get_objection_handler

ENTREGÁVEIS:
- agents/framework/ package: base, registry, sandbox, guardrails, context_injection
- Agent spec schema (YAML/JSON) com: id, role, system_prompt, tools, guardrails, output_schema
- LangGraph graphs para cada tipo de agente
- Test harness: pytest + fixtures + mock LLM + scenario testing
- Deployment: container images por agente, K8s Deployment + KEDA scaling
```

---

### Prompt 2.2 - Daily Autonomous Cycle (Scout + Validator + Architect + Maestro)

```
Atue como um Engenheiro de Automação IA especialista em workflows agendados, agentes autônomos e governança.
Implemente o ciclo diário autônomo (05:30-06:30 BRT) que descobre, valida, cria agentes e atualiza contexto.

FLUXO DIÁRIO (Orquestrado via Temporal.io ou Celery Beat + Redis Lock):

05:30 - INGESTÃO DE DADOS (Paralelo):
├── Ads Metrics: Google, Meta, TikTok, LinkedIn (gasto, cliques, CPA, ROAS 24h/7d)
├── CRM Pipeline: Leads, qualificados, reuniões, perdas, objeções frequentes
├── Gateway Revenue: Pagos, pendentes, estornos, taxas, COGS, margem líquida real
└── Demand Signals: Google Trends, Semrush, Ad Libraries, Marketplaces, Social listening

05:45 - INTELIGÊNCIA DIÁRIA (Sequencial com checkpoints):
├── ScoutAgent: Coleta sinais → Identifica oportunidades/nichos → Score demanda
├── ValidatorAgent: Para cada oportunidade → Margem líquida, CAC real/projetado, LTV, Payback
│   └── Guardrails: min_margin_pct (25%), max_cac_payback (30d), min_ltv_cac (3x), min_conv_rate (2%)
├── ArchitectAgent (Condicional): Se nicho recorrente sem especialista → Gera spec + sandbox test
└── MaestroAgent: Consolida → Atualiza catálogo, preços, scripts, ângulos, regras mídia → Nova context_version

06:00 - PUBLICAÇÃO ATÔMICA:
├── Transação DB: Salva business_contexts + Atualiza active_context_pointer
├── Event Bus: PUBLICA CONTEXT_UPDATED (NATS) → Agents hot-reload
├── Workers: Media Sync (orçamentos/criativos) + Agent Runtime Sync

06:30 - SMOKE TEST + ROLLBACK:
├── Healthchecks: Contexto ativo, agents carregaram, webhooks OK, CAPI disparando
├── Se falha: Rollback automático (previous_version) + Alerta crítico
└── Sucesso: Log auditoria SUCCESS + Métricas de execução

GUARDRAILS OBRIGATÓRIOS NO CICLO:
- max_new_agents_per_day: 2
- max_daily_price_change_pct: 15%
- max_daily_budget_shift_pct: 25%
- min_net_margin_pct: 25%
- prohibited_claims: ["resultado garantido", "lucro certo", "dinheiro rápido"]
- Human approval required: novos agentes > 2/dia, variação preço > 15%, verba > 25%

ENTREGÁVEIS:
- daily_cycle/ workflow (Temporal.io) ou Celery tasks com Redis distributed lock
- ScoutAgent, ValidatorAgent, ArchitectAgent, MaestroAgent implementados
- Context versioning: schema JSON (daily_business_context), validação Pydantic, atomic pointer
- Media Sync Worker: Itera channel_media_directives → APIs Ads (idempotency key)
- Agent Runtime Sync: Push context_version para agentes ativos (WebSocket/polling)
- Rollback Automation: Restaura pointer, reverte orçamentos (snapshot), notifica
- Observabilidade: Duração por etapa, success/failure, métricas de mudança
- Testes: Chaos testing (API down, DB lock, partial failure), contract tests
```

---

### Prompt 2.3 - Reactive Agents (Closer WhatsApp + Setter Instagram + Media Buyer)

```
Atue como um Engenheiro de IA Conversacional especialista em vendas consultivas, WhatsApp Business API e baixa latência.
Implemente os agentes reativos de atendimento e vendas em tempo real (< 3s latência p99).

ARQUITETURA REATIVA:
```
Lead Message (Webhook) 
    → API Gateway (Kong) 
    → Agent Router (Canal + Intenção) 
    → Context Store (Read: context_version cached) 
    → Specialist Agent (LangGraph + System Prompt Versionado) 
    → Response + Actions (CRM tags, Checkout, Followup) 
    → Analytics Event (Latência, Sentimento, Outcome)
```

AGENTES PARA IMPLEMENTAR:

### 1. CloserAgent (WhatsApp Business API - Cloud API)
- **Canal**: WhatsApp (Meta Cloud API) - Template messages + Session messages
- **Latência alvo**: < 3s p99
- **System Prompt Versionado**: Injetado do context_version ativo
- **Fluxo Persuasivo** (Diagnóstico → Conexão Dor-Benefício → Prova → Oferta → Fechamento)
- **Guardrails**: Preço fixo (variação máx 15%), desconto máx 10%, parcelamento até 12x
- **Tools**: create_checkout, update_crm_tags, send_proof, calculate_roi, check_availability
- **Output Schema**: lead_stage, fit_score, recommended_offer, objection_detected, next_action, handoff_to_human
- **Fallback Humano**: Se objection = "reembolso/disputa" ou negociação > desconto_max → handoff_to_human=true

### 2. SetterAgent (Instagram DM API + Facebook Messenger)
- **Canal**: Instagram DM (Graph API) + Messenger
- **Função**: Qualificação (BANT light), agendamento call, entrega lead magnet
- **Latência alvo**: < 2s p99
- **Handoff**: Lead qualificado → CloserAgent (transferência de contexto preservada)

### 3. MediaBuyerAgent (Background/Scheduled - não conversacional)
- **Frequência**: A cada 15 min (durante horário comercial) + 06:00 sync completo
- **Ações**: Ajuste bid/budget, pausa campanhas CPA > teto, ativa criativos vencedores
- **Guardrails**: max_daily_budget_shift_pct (25%), target_cpa/roas por oferta
- **Input**: Analytics Lake (ClickHouse) + Ads APIs metrics tempo real
- **Output**: Plano de ações + execução via Ads Sync Worker

STACK TÉCNICA:
- **LLM Gateway**: LiteLLM (routing, fallback, caching, cost tracking)
- **Primary**: Claude 3.5 Sonnet (complexo), Haiku (rápido/barato)
- **Cache Semântico**: Redis + Embeddings (perguntas similares → resposta cached)
- **Message Queue**: NATS JetStream (webhooks → agent processing)
- **Rate Limiting**: Por lead (max 30 msg/min), por agente (tokens/min)
- **Session Management**: Redis (conversa ativa, context_version, message history)

ENTREGÁVEIS:
- reactive_agents/ package: closer, setter, media_buyer
- WhatsApp Cloud API integration (webhook verify, template management, session management)
- Instagram DM API integration (webhook, handoff protocol)
- Prompt templates versionados (YAML) com injeção de context_version
- Output schema validation (Pydantic) + CRM sync automático
- Load testing: Locust/k6 simulando 1000 conversas simultâneas
- Latency profiling: p50, p95, p99 por tipo de mensagem
```

---

### Prompt 2.4 - Creative Agents (Copy + Image + Video Scripts)

```
Atue como um Diretor Criativo Técnico especialista em IA generativa para marketing direto (copy, image, video).
Crie agentes que geram criativos de alta conversão por plataforma e ângulo.

AGENTES CRIATIVOS:

1. **CopywriterAgent** (Por plataforma + ângulo):
   - Input: Oferta (context_version), ângulo (hook), plataforma, formato, ICP, provas
   - Output: Headlines (5-10), Primary text (3 variações), CTAs, UTMs sugeridos
   - Plataformas: Meta (Feed, Stories, Reels), Google (RSA, YouTube), TikTok, LinkedIn, Email
   - Frameworks: PAS, AIDA, BAB, 4U, QUEST, Antes/Depois/Ponte
   - Guardrails: Sem prohibited_claims, compliance políticas cada plataforma

2. **ImagePromptAgent** (Para Midjourney/DALL-E/Stable Diffusion):
   - Input: Conceito, estilo da marca, formato (1:1, 9:16, 4:5), plataforma
   - Output: Prompts otimizados (positive + negative), parâmetros (--ar, --stylize, --v)
   - Variações: Hero shot, lifestyle, social proof, before/after, carousel frames
   - Brand consistency: Style guide injetado (cores, tipografia, logo placement)

3. **VideoScriptAgent** (Roteiros 15s-3min):
   - Input: Ângulo, oferta, prova, objeção alvo, formato (Reels, Shorts, Ads, VSL)
   - Output: Roteiro cena-a-cena (visual + áudio), timing, hooks de retenção, CTA
   - Estruturas: Problem-Agitate-Solve, Story-Value-CTA, Demo-Proof-Offer
   - Variações: Founder-led, UGC-style, Animation motion graphics, Screen-record demo

4. **CreativeVariationAgent** (Teste A/B automatizado):
   - Input: Criativo vencedor + métricas
   - Output: 3-5 variações controladas (hook, imagem, CTA, formato)
   - Tracking: creative_id → utm_content → performance attribution

INTEGRAÇÃO:
- Consome context_version (active_offers, persuasion_playbook, creative_angles)
- Salva assets no S3/MinIO com metadados (offer_id, angle_id, platform, version)
- Publica no Creative Library (CRM/Notion/Airtable) para aprovação humana (SHADOW_TEST → ACTIVE)
- Métricas: CTR, Hook Rate, Hold Rate, CPA, ROAS por creative_id

ENTREGÁVEIS:
- creative_agents/ package: copywriter, image_prompt, video_script, variation
- Prompt templates por plataforma/formato/ângulo (versionados)
- Integration: Midjourney API (GoAPI), DALL-E 3, Runway/Pika (video), ElevenLabs (voice)
- Quality gates: Compliance checker (políticas Meta/Google/TikTok), Brand checker
- A/B test designer: Statistical power calculator, minimum sample size, duration
- Dashboard: Creative performance por offer/angle/platform/creative_id
```

---

## FASE 3: INTEGRAÇÕES E PLATAFORMAS DE ANÚNCIOS (Semanas 8-11)

### Prompt 3.1 - Ads Platform Adapters (Unified Interface)

```
Atue como um Engenheiro de Integrações especialista em APIs de anúncios (Google, Meta, TikTok, LinkedIn, Microsoft, DSPs).
Crie adapters unificados com interface comum para gestão de campanhas, criativos, relatórios.

INTERFACE COMUM (Abstract Base Class):
```python
class AdsPlatformAdapter(ABC):
    # Auth
    @abstractmethod async def authenticate(self) -> AuthTokens
    @abstractmethod async def refresh_token(self) -> AuthTokens
    
    # Campaigns
    @abstractmethod async def list_campaigns(self, filters) -> List[Campaign]
    @abstractmethod async def create_campaign(self, spec) -> Campaign
    @abstractmethod async def update_campaign(self, id, updates) -> Campaign
    @abstractmethod async def pause_campaign(self, id) -> bool
    
    # Ad Sets / Ad Groups
    @abstractmethod async def list_ad_sets(self, campaign_id) -> List[AdSet]
    @abstractmethod async def update_budget(self, ad_set_id, daily_budget) -> AdSet
    @abstractmethod async def update_bid(self, ad_set_id, bid_strategy) -> AdSet
    
    # Creatives / Ads
    @abstractmethod async def create_creative(self, spec) -> Creative
    @abstractmethod async def upload_asset(self, file, type) -> Asset
    @abstractmethod async def create_ad(self, ad_set_id, creative_id) -> Ad
    
    # Reporting
    @abstractmethod async def get_metrics(self, entity_ids, date_range, metrics) -> MetricsResult
    @abstractmethod async def get_insights(self, entity_id, breakdown) -> Insights
    
    # Audiences
    @abstractmethod async def create_custom_audience(self, spec) -> Audience
    @abstractmethod async def create_lookalike(self, source_audience, spec) -> Audience
    
    # Conversions API / Offline
    @abstractmethod async def send_conversion(self, event) -> ConversionResult
    @abstractmethod async def send_offline_conversions(self, events) -> BatchResult
```

PLATAFORMAS OBRIGATÓRIAS:

| Plataforma | API Version | Auth | Recursos Críticos |
|------------|-------------|------|-------------------|
| **Google Ads** | v17+ | OAuth2 (MCC) | RSA, Performance Max, YouTube, Offline Conversions, Enhanced Conversions |
| **Meta Ads** | v22+ | OAuth2 (Business Manager) | CAPI, Advanced Matching, Advantage+, Creative API, Async Jobs |
| **TikTok Ads** | v1.3+ | OAuth2 (Business Center) | Events API, Web Events, Offline, Creative Center, Spark Ads |
| **LinkedIn Ads** | 202406 | OAuth2 (3-legged) | Conversion API, Lead Gen Forms, Matched Audiences, Document Ads |
| **Microsoft Ads** | v13 | OAuth2 (MCC) | UET, Offline Conversions, RSA, Audience Ads |
| **Pinterest Ads** | v5+ | OAuth2 | Conversion API, Shopping Ads, Idea Pins |
| **Kwai Ads** | v2+ | OAuth2 | Events API, Feed Ads, Live Commerce |
| **X/Twitter Ads** | v2+ | OAuth2 | Website Cards, Conversion API |
| **Amazon DSP** | 2024+ | OAuth2 | RTB, Audience Builder, Creative API |
| **Criteo** | v2024-01 | API Key | Commerce Audiences, Dynamic Retargeting |

RECURSOS TRANSVERSAIS:
- **Rate Limiting**: Token bucket por plataforma (respeita headers X-RateLimit)
- **Retry + Circuit Breaker**: Exponential backoff, 5xx/429 → retry, 4xx → dead letter
- **Idempotency**: Keys por operation (context_version + platform + entity_id)
- **Batch Operations**: Onde APIs suportam (Meta Async Jobs, Google Batch Jobs)
- **Webhook Handlers**: Para real-time updates (creative approval, spend alerts)
- **Credential Rotation**: Automática via Secrets Manager + key rotation schedule

ENTREGÁVEIS:
- ads_adapters/ package: base + 10 adapters concretos
- Unified schema (Pydantic) para Campaign, AdSet, Creative, Metrics, Audience
- Adapter factory + registry (plugin pattern)
- Integration tests com sandbox de cada plataforma
- Mock adapters para testes unitários/CI
- Dashboard: Sync status, API health, rate limit usage, error rates por plataforma
- Documentation: OpenAPI specs por adapter, migration guides
```

---

### Prompt 3.2 - CRM Integration (Kommo/HubSpot/Pipedrive - Unified)

```
Atue como um Engenheiro de Integrações CRM especialista em sincronização bidirecional, webhooks e custom fields.
Crie integração unificada para Kommo (AmoCRM), HubSpot, Pipedrive com fallback e sync confiável.

REQUISITOS:
1. **Unified CRM Interface**: Mesma API para create/update lead, deal, contact, tags, custom fields
2. **Bidirectional Sync**: Plataforma → CRM (leads, vendas, atribuição) + CRM → Plataforma (stage changes, tags)
3. **Webhook Handlers**: Lead created, deal updated, stage changed, tag added, custom field changed
4. **Field Mapping**: Configuração declarativa (YAML) mapeando campos internos → CRM fields
5. **Conflict Resolution**: Last-write-wins com timestamp, merge strategy por campo
6. **Rate Limiting**: Respeita limites de cada API (Kommo: 7 req/s, HubSpot: 100 req/10s, Pipedrive: 80 req/2s)
7. **Retry + DLQ**: Exponential backoff, dead letter queue para falhas persistentes
8. **Historical Sync**: Backfill inicial + incremental (cursor based)

CAMPOS OBRIGATÓRIOS PARA SINCRONIZAR:
- Lead: email, phone, name, utm_source, utm_medium, utm_campaign, utm_content, utm_term
- Click IDs: gclid, fbclid, ttclid, li_fat_id, msclkid, twclid, pin_id, epik, dclid
- Attribution: first_touch, last_touch, multi_touch (JSON), context_version
- Scoring: fit_score (0-100), temperature (cold/warm/hot), lead_stage
- Tags: interest, objection, source_channel, agent_id, offer_id
- Deal: value, currency, stage, probability, expected_close_date, offer_id, margin
- Custom: context_version, cac_estimated, roi, ltv_predicted

ESPECÍFICO POR CRM:

**Kommo (AmoCRM)**:
- Webhooks: lead_add, lead_update, lead_delete, contact_add, deal_status_changed
- Custom Fields: Cria/atualiza via API (utm_*, click_ids, attribution_json, context_version)
- Pipelines: Múltiplos funis por oferta/nicho
- Digital Pipeline: Automações nativas (webhook → action)

**HubSpot**:
- Properties: Cria custom properties (group: "trafego_pago")
- Associations: Lead ↔ Deal ↔ Contact ↔ Company
- Workflows: Trigger por property change (stage, tags, score)
- Lists: Active lists para segmentação (ex: "Leads quentes OF-102")

**Pipedrive**:
- Custom Fields: Person, Deal, Organization
- Webhooks: deal.add, deal.update, deal.stage_changed, person.add
- Activities: Auto-cria activities para follow-up (call, meeting, email)

ENTREGÁVEIS:
- crm_integration/ package: unified interface + 3 adapters
- Field mapping config (YAML) por CRM + versão
- Webhook receiver com validação HMAC + deduplicação
- Sync engine: Incremental (cursor) + Full (on-demand) + Conflict resolution
- Health monitoring: Sync lag, error rate, webhook delivery rate
- Migration tool: Export/import field mappings entre CRMs
```

---

### Prompt 3.3 - WhatsApp Business API (Cloud API) Integration

```
Atue como um Especialista em WhatsApp Business API (Meta Cloud API) para vendas conversacionais em escala.
Implemente integração completa: webhooks, templates, sessões, media, agentes.

RECURSOS OBRIGATÓRIOS:
1. **Cloud API Setup**: App creation, Business Verification, Phone Number registration, Webhook config
2. **Template Management**: Criação, aprovação, versionamento, categorias (MARKETING, UTILITY, AUTHENTICATION)
3. **Session Management**: 24h window (session messages), fora da janela (template messages)
4. **Message Types**: Text, Image, Document, Video, Audio, Location, Contacts, Interactive (Buttons, Lists, CTA)
5. **Webhooks**: messages, message_template_status_update, phone_number_quality_update, account_update
6. **Media Handling**: Upload/download (S3), cache, CDN, expiração, formatos suportados
7. **Rate Limits**: Tier-based (1K, 10K, 100K, 1M msgs/24h), queue com backpressure
8. **Phone Number Quality**: Monitoramento (GREEN/YELLOW/RED), alertas, migração automática
9. **Business Profile**: Atualização automática (description, address, email, website, hours)

INTEGRAÇÃO COM AGENTES:
- Webhook receptor → Validação HMAC → NATS JetStream (topic: whatsapp.inbound)
- Agent Router → CloserAgent/SetterAgent (contexto + histórico)
- Resposta do agente → Queue saída → Rate limiter → Cloud API send
- Status callbacks: sent → delivered → read → failed (atualiza CRM + Analytics)

TEMPLATE STRATEGY:
- **Aprovação prévia**: Templates para fora da janela 24h (follow-up, cobrança, onboarding)
- **Variáveis dinâmicas**: {{1}} = nome, {{2}} = oferta, {{3}} = link, {{4}} = vendedor
- **Categorias**: MARKETING (promo), UTILITY (confirmação, lembrete), AUTHENTICATION (OTP)
- **Idiomas**: pt_BR (primário), en_US, es_ES (expansão)

MÉTRICAS E OBSERVABILIDADE:
- Delivery rate, Read rate, Response rate, Conversation rate
- Latency: webhook received → agent response → message sent
- Template rejection reasons, Quality score trends
- Cost per conversation (Meta pricing por categoria)

ENTREGÁVEIS:
- whatsapp_integration/ package: client, webhook, templates, media, sessions
- Template manager: CRUD + approval polling + versioning + A/B testing
- Session store: Redis (phone_number → session_data, expires 24h + grace)
- Outbound queue: Priority queue (agent response > template broadcast > broadcast)
- Rate limiter: Token bucket por phone number + global tier limit
- Health checks: API connectivity, webhook delivery, template status, quality score
- Runbook: Quality score drop, template rejections, webhook failures, tier upgrade
```

---

## FASE 4: AUTOMAÇÃO AVANÇADA (Semanas 12-15)

### Prompt 4.1 - Funnel Automation (Landing → CRM → Sequences)

```
Atue como um Arquiteto de Automação de Marketing especialista em funis de venda, lead nurturing e conversão.
Crie o motor de automação de funis: Landing Page → Lead Capture → CRM → Sequences (Email/WhatsApp) → Sale.

COMPONENTES:

1. **Landing Page Builder** (Headless + React):
   - Componentes: Hero, Benefícios, Prova Social, FAQ, Checkout/CTA, Countdown
   - A/B Test nativo: Headline, Hero image, CTA text, Form fields, Price display
   - UTM preservation: Hidden fields + cookie + localStorage backup
   - Click ID capture: gclid, fbclid, ttclid, li_fat_id auto-populated
   - Webhook on submit: Lead created → CRM + Agent notification
   - Deploy: Static export (Next.js) → S3 + CloudFront (edge, < 100ms TTFB)

2. **Form & Lead Capture**:
   - Progressive profiling: Pergunta 1-2 campos por visita
   - Validação: Email (MX check), Phone (WhatsApp check), CPF/CNPJ (validação BR)
   - Honeypot + Turnstile (Cloudflare) anti-bot
   - Duplicate detection: Email/phone/fingerprint → update existing lead

3. **Sequence Engine** (State Machine via Temporal/LangGraph):
   - **Email Sequences**: Welcome → Education → Proof → Offer → Urgency → Downell
   - **WhatsApp Sequences**: Opt-in → Valor → Pergunta diagnóstica → Oferta → Fechamento
   - **Triggers**: Time-based, Action-based (click, reply, purchase, no-action), Score-based
   - **Branching**: If/else por tags, stage, fit_score, objection, canal preferido
   - **Personalization**: Merge tags (nome, oferta, vendedor, link único, deadline)

4. **Lead Scoring & Routing**:
   - Demográfico: ICP fit (cargo, empresa, faturamento, nicho)
   - Comportamental: Páginas visitadas, emails abertos, clicks, respostas, tempo site
   - Firmográfico: Enriquecimento (Clearbit, Apollo, CNPJ.io)
   - Score → Rota: Hot (0-5min) → Closer WhatsApp, Warm → Setter Instagram, Cold → Nurture Email

5. **Conversion Tracking**:
   - Eventos: form_submit, email_open, email_click, whatsapp_reply, checkout_start, purchase
   - Attribution: First touch, Last touch, Linear, Time decay, U-shaped (configurável)
   - Revenue attribution: Sale → original source/campaign/creative/agent

ENTREGÁVEIS:
- funnel_automation/ package: landing_builder, form_capture, sequence_engine, scoring, routing
- Visual flow builder (React Flow) para sequences + JSON export/import
- Template library: 20+ sequences prontas (B2B, B2C, High-ticket, Low-ticket, Webinar, PLF)
- A/B Test framework: Statistical significance, auto-promote winner, minimum sample
- Integration: SendGrid/Resend (email), WhatsApp Cloud API, SMS (Twilio), Push (OneSignal)
- Analytics: Funnel visualization, drop-off analysis, cohort analysis, LTV by source
```

---

### Prompt 4.2 - A/B Testing Framework (Statistical Rigor)

```
Atue como um Cientista de Dados especialista em experimentação online, testes A/B bayesianos e frequentistas.
Crie framework de A/B testing rigoroso para: criativos, ângulos, landing pages, preços, scripts de vendas.

REQUISITOS METODOLÓGICOS:
1. **Frequentista**: Two-proportion z-test (conversão), t-test (revenue), Sequential testing (SPRT)
2. **Bayesiano**: Beta-Binomial (conversão), Gamma-Poisson (revenue), Probabilidade de ser melhor
3. **Power Analysis**: MDE calculado automaticamente, sample size calculator, duration estimator
4. **Multiple Testing**: Bonferroni, Benjamini-Hochberg (FDR), Sequential correction
5. **Segmentação**: Por canal, dispositivo, geografia, novo/retorno, score lead
6. **Guardrails**: Minimum sample, maximum duration, early stopping (futility/superiority)

TESTES SUPORTADOS:
- **Creative Test**: Hook, Image, Video, Copy, CTA, Format (utm_content tracking)
- **Angle Test**: Value prop, Pain point, Benefit cluster, Story vs Demo
- **Landing Test**: Headline, Hero, Form fields, Social proof, Price display, FAQ
- **Price Test**: Price points, Anchoring, Discount framing, Bundle vs Individual
- **Script Test**: Opening, Discovery questions, Objection handlers, Close technique
- **Audience Test**: Lookalike % vs Interest, Broad vs Narrow, Exclusion lists

ARQUITETURA:
```
Experiment Definition (YAML) 
    → Randomization Service (Consistent hashing user_id) 
    → Variant Assignment (Cookie + DB) 
    → Event Collection (Analytics Lake) 
    → Analysis Engine (Frequentist + Bayesian) 
    → Decision Engine (Auto-promote / Continue / Stop) 
    → Notification + Rollout
```

FEATURES AVANÇADAS:
- **Multi-armed Bandit**: Thompson Sampling para alocação adaptativa (exploração/explotação)
- **Contextual Bandit**: Features do usuário (device, geo, hour, lead_score) → variant
- **CUPED**: Variance reduction usando pre-experiment data
- **Interference Detection**: Network effects, spillover entre variantes
- **Long-term Effects**: Delayed conversions, retention, LTV (não só conversão imediata)

ENTREGÁVEIS:
- ab_testing/ package: randomization, assignment, analysis (frequentist+bayesian), decision
- Experiment DSL (YAML): hypothesis, variants, metrics, segments, guards, duration
- Dashboard: Real-time results, confidence intervals, probability to be best, expected loss
- Auto-promotion: Se P(better) > 95% e expected loss < 1% → promote winner
- Integration: Ads platforms (creative test), Landing pages, Agent scripts, Pricing
- Audit trail: All decisions logged, reproducible analysis, GDPR compliant
```

---

### Prompt 4.3 - Lead Qualification & Enrichment Agents

```
Atue como um Engenheiro de Dados de Vendas especialista em lead scoring, enriquecimento e qualificação automática.
Crie agentes que qualificam, enriquecem e roteiam leads em tempo real.

AGENTES:

1. **EnrichmentAgent** (Background, async):
   - Input: Email, Phone, Company name, CNPJ
   - Sources: Clearbit, Apollo, CNPJ.io, ReceitaWS, LinkedIn, Hunter, RocketReach
   - Output: Company size, revenue, tech stack, decision makers, social profiles, funding
   - Cache: 30 dias (company), 7 dias (person), Redis + PostgreSQL
   - Fallback chain: Premium → Free → Manual

2. **QualificationAgent** (Real-time, < 500ms):
   - Input: Lead data + Enrichment + Behavioral (pages, emails, clicks) + Context (offer, ICP)
   - Model: Gradient Boosting (XGBoost/LightGBM) treinado em historical conversions
   - Features: 50+ (demographic, firmographic, technographic, behavioral, contextual)
   - Output: fit_score (0-100), temperature (cold/warm/hot), ICP_tier (A/B/C), recommended_action
   - Explainability: SHAP values → top 5 reasons para score

3. **RoutingAgent** (Real-time):
   - Input: Qualified lead + Agent availability + Specialization + Load
   - Algorithm: Weighted round-robin + Skill match + Load balancing
   - Channels: WhatsApp (Closer), Instagram (Setter), Email (Nurture), Call (Agendamento)
   - SLA: Hot lead → agente em < 2min, Warm → < 30min, Cold → nurture queue

4. **ObjectionDetectionAgent** (Streaming, per message):
   - Input: Message text + Context (offer, stage, history)
   - Model: Classificação multi-label (Preço, Confiança, Tempo, Autoridade, Necessidade, Concorrente)
   - Output: objection_type, confidence, suggested_handler, escalation_needed
   - Real-time: Injected no system_prompt do CloserAgent para resposta contextual

INTEGRAÇÃO:
- Webhook lead_created → EnrichmentAgent (async) → QualificationAgent → RoutingAgent
- Conversation streaming → ObjectionDetectionAgent → CloserAgent context update
- CRM sync: fit_score, temperature, ICP_tier, enrichment_data, objection_history
- Analytics: Qualification rate, routing accuracy, objection frequency, conversion by score

ENTREGÁVEIS:
- lead_intelligence/ package: enrichment, qualification, routing, objection_detection
- ML Pipeline: Feature store (Feast), Training (MLflow), Serving (Triton/BentoML), Monitoring (Evidently)
- Model registry: Versioning, A/B model testing, Shadow deployment, Rollback
- Feature engineering: 100+ features documentadas, data dictionary, lineage
- Training data: Labeling pipeline (won/lost deals → positive/negative), active learning loop
- Dashboard: Score distribution, feature importance, model drift, prediction latency
```

---

## FASE 5: OBSERVABILIDADE, SEGURANÇA E ESCALA (Semanas 16-18+)

### Prompt 5.1 - Observability Stack (Grafana + Loki + Tempo + Prometheus)

```
Atue como um Engenheiro de Observabilidade Sênior especialista em stack LGTM (Loki, Grafana, Tempo, Mimir/Prometheus).
Implemente observabilidade completa: métricas, logs, traces, alertas, dashboards, SLOs.

STACK:
- **Metrics**: Prometheus (Mimir para multi-tenancy/long-term) + Alertmanager
- **Logs**: Loki + Promtail (structured JSON, labels: service, environment, version, trace_id)
- **Traces**: Tempo + OpenTelemetry Collector (OTLP) + Sampling (tail-based 100% errors, 10% success)
- **Visualization**: Grafana (dashboards as code - JSONnet/Grafonnet)
- **Alerting**: Alertmanager + PagerDuty/Slack/Email + Inhibition rules + Silences
- **SLO/SLI**: SLOs definidos por serviço, error budgets, burn rate alerts

INSTRUMENTAÇÃO OBRIGATÓRIA POR SERVIÇO:
- **RED Metrics**: Rate, Errors, Duration (p50, p95, p99) por endpoint
- **USE Metrics**: Utilization, Saturation, Errors (CPU, Mem, Disk, Network, Connections)
- **Business Metrics**: Revenue/min, Orders/min, Conversion rate, CAC, ROAS, Margin, Active agents
- **Agent Metrics**: Latency, Tokens, Cost, Success rate, Handoff rate, Objection detection accuracy
- **Queue Metrics**: Depth, Lag, Processing time, Dead letter count (NATS, Celery, Redis Streams)
- **Database Metrics**: Connections, Query latency, Lock waits, Replication lag, Cache hit ratio

DASHBOARDS ESSENCIAIS (1 por serviço + cross-cutting):
1. **Platform Overview**: Revenue tempo real, ROAS, CAC, Margem, Gasto ads, Leads pipeline
2. **API Gateway**: RPS, Latency, Error rate, Top endpoints, Rate limit hits
3. **Payment Orchestrator**: Success rate, Latency, Gateway health, Split accuracy, Reconciliation status
4. **Attribution/CAPI**: Events sent/delivered/failed/deduped por plataforma, latency, revenue attributed
5. **Agents Runtime**: Active conversations, Latency p99, Tokens/min, Cost/conv, Handoff rate
6. **Daily Cycle**: Execution duration, Success/failure, Context version, Changes applied, Rollbacks
7. **Ads Sync**: Platform sync status, Budget utilization, Creative approval, API errors
8. **Infrastructure**: K8s (pods, nodes, HPA), Databases, Cache, Message queues, Disk/CPU/Mem

ALERTAS CRÍTICOS (PagerDuty - Page):
- Revenue drop > 20% vs baseline (5min window)
- Payment webhook failure rate > 1%
- CAPI delivery failure rate > 5%
- Agent latency p99 > 10s
- Daily cycle failure or rollback
- Database primary down / replication lag > 60s
- Kubernetes pod crash loop / OOM kills
- Gateway (Stripe/MP/Asaas) API unavailable

ALERTAS DE AVISO (Slack - Ticket):
- Conversion rate drop > 10%
- Budget utilization > 90% ou < 10%
- Agent handoff rate > 15%
- Queue lag > 1000 messages
- Disk usage > 80%
- Certificate expiry < 30 days

ENTREGÁVEIS:
- observability/ package: dashboards (JSONnet), alerts (YAML), recording rules, SLO definitions
- OpenTelemetry Collector config: Receivers, Processors (batch, tail-sampling, transform), Exporters
- Service instrumentation library (Python): Auto-instrument FastAPI, SQLAlchemy, Redis, NATS, httpx
- Log format standard: JSON com trace_id, span_id, service, version, environment, level, message, fields
- Runbooks: Links nos alertas, playbooks para cada alerta crítico
- Synthetic monitoring: API health checks, user journey (lead → sale), webhook delivery
```

---

### Prompt 5.2 - Security & Compliance (LGPD, PCI, SOC 2 Ready)

```
Atue como um Arquiteto de Segurança especialista em Zero Trust, LGPD/GDPR, PCI-DSS e compliance financeiro.
Implemente controles de segurança end-to-end para plataforma de pagamentos e dados sensíveis.

CONTROLES OBRIGATÓRIOS:

1. **Network Security (Zero Trust)**:
   - mTLS everywhere (Istio Ambient / Sidecar): Service-to-service, Ingress, Egress
   - NetworkPolicies: Default deny, explicit allow por namespace/label
   - Egress control: Apenas APIs permitidas (Ads, Gateways, CRM, WhatsApp) via egress gateway
   - Private endpoints: RDS, ElastiCache, MSK, S3 via VPC Endpoints (Interface/Gateway)
   - WAF: AWS WAF + Shield Advanced (rate limiting, IP reputation, bot control, custom rules)

2. **Data Protection**:
   - Encryption at rest: AES-256-GCM (AWS KMS) - RDS, Redis, S3, EBS, Secrets Manager
   - Encryption in transit: TLS 1.3 only (min_version=TLSv1.3), HSTS, Certificate pinning
   - PII Handling: Tokenização (email, phone, CPF, card) via Vault/HashiCorp ou AWS KMS
   - Field-level encryption: CPF, card, bank account em DB (pgcrypto / application-level)
   - Key rotation: Automática (90 dias), manual emergency rotation procedure

3. **Identity & Access**:
   - Auth: Keycloak (OIDC/SAML) + MFA (TOTP, WebAuthn/FIDO2) obrigatório
   - RBAC: Roles (admin, manager, operator, agent, viewer, auditor) + Permissions granular
   - Service Accounts: Workload Identity (IRSA), least privilege, short-lived tokens (STS)
   - Session: JWT (RS256), 15min access + 24h refresh, revocation list (Redis)
   - Audit: All auth events (login, MFA, token refresh, permission change) → Immutable log

4. **LGPD/GDPR Compliance**:
   - Consent Management: Granular (marketing, analytics, personalization, necessary), versionado
   - Data Subject Rights API: Access, Rectification, Erasure, Portability, Restriction (automated)
   - DPIA: Documentado para processamento de alto risco (profiling, automated decisions)
   - DPO: Contato registrado, breach notification < 72h (automated detection + workflow)
   - Records of Processing (ROPA): Auto-generated from data catalog + flow diagrams
   - Data Retention: Automated enforcement (config por tabela), legal hold override

5. **PCI-DSS (SAQ A-EP / Service Provider)**:
   - Card data: Nunca toca nossa infra (Stripe Elements, MP Checkout Transparente, Asaas iFrame)
   - Network segmentation: CDE isolado, quarterly ASV scans, annual penetration test
   - Logging: All access to payment pages/systems, immutable, 1 year retention
   - Vulnerability Management: SAST/DAST/SCA no CI/CD, monthly scans, 30-day SLA critical

6. **Application Security**:
   - SAST: Semgrep + Bandit + CodeQL no PR (gate)
   - DAST: OWASP ZAP em staging (weekly)
   - SCA: Dependabot + Trivy + Syft (SBOM), auto-PR para updates
   - Secrets: GitLeak/TruffleHog pre-commit, 1Password/Secrets Manager runtime
   - WAF Rules: OWASP Top 10, rate limiting por IP/user, bot detection, custom (SQLi, XSS, path traversal)

7. **Incident Response**:
   - Runbooks: Data breach, Payment fraud, Account takeover, API abuse, Ransomware
   - Forensics: Immutable logs (Loki + S3), disk snapshots (Velero), memory dumps
   - Communication: Status page, customer notification templates, regulator templates
   - Post-mortem: Blameless, timeline, root cause, action items, tracking

ENTREGÁVEIS:
- security/ package: policies, controls, compliance evidence, automation
- Terraform modules: WAF, KMS, Secrets Manager, IAM, Network Policies, Private Endpoints
- Keycloak config: Realms, clients, flows, mappers, themes, brute force protection
- Consent Management Service: API + UI + Webhook (consent change → downstream sync)
- DSR Automation: API endpoints + workflow engine (Temporal) + verification + audit trail
- Security Testing Pipeline: SAST/DAST/SCA/Secrets scan + Gates + Reporting
- Compliance Dashboard: Control status, evidence links, audit findings, remediation tracking
- Penetration Test Scope + Rules of Engagement + Annual Schedule
```

---

### Prompt 5.3 - Disaster Recovery & Chaos Engineering

```
Atue como um Engenheiro de Confiabilidade (SRE) especialista em DR, Chaos Engineering e capacity planning.
Implemente estratégia completa de recuperação de desastres e validação contínua de resiliência.

RTO/RPO TARGETS:
| Cenário | RPO | RTO | Estratégia |
|---------|-----|-----|------------|
| Pod/Node failure | 0 | < 30s | K8s self-healing, PDB, multi-AZ |
| AZ failure | 0 | < 2min | Multi-AZ deployment, cross-AZ replication |
| Region failure | < 1h | < 30min | Cross-region backup, Terraform recreate |
| Data corruption | < 5min | < 15min | PITR (RDS), WAL-G, ClickHouse backup |
| Ransomware | < 24h | < 4h | Immutable backups, air-gapped, tested restore |

COMPONENTES DE DR:

1. **Backup Strategy**:
   - RDS: Automated backups (35 days) + Point-in-time recovery + Cross-region snapshot copy
   - Redis: RDB snapshots (hourly) + AOF + Cross-region replication (Global Datastore)
   - ClickHouse: S3 backups (daily incremental, weekly full) + Schema versioning
   - Kubernetes: Velero (daily) + CRDs + PV snapshots + Cross-region bucket
   - Secrets: 1Password/Secrets Manager versioning + Offline encrypted export (monthly)
   - Code/Config: Git (source of truth) + ArgoCD (desired state) + Helm charts versioned

2. **Restore Automation**:
   - Runbooks executáveis (Temporal workflows): Restore RDS, Redis, ClickHouse, K8s, DNS
   - DR Drill: Mensal (partial), Trimestral (full region failover), Anual (ransomware scenario)
   - Validation: Automated smoke tests pós-restore (API health, data integrity, agent functionality)
   - Runbook as Code: Markdown + Scripts + Temporal workflows versionados no Git

3. **Chaos Engineering (LitmusChaos / Chaos Mesh)**:
   - **Experimentos Contínuos (CI/CD)**: Pod kill, CPU stress, Memory stress, Network latency/loss
   - **Game Days (Mensais)**: AZ failure, Region failure, Dependency failure (Ads API, Gateway, CRM)
   - **Experimentos Agendados**: DB primary failover, Redis failover, Kafka controller failover
   - **Métricas de Resiliência**: MTTR, Availability, Error budget consumption, Blast radius
   - **Auto-remediation**: K8s operators (self-healing), Circuit breakers, Fallback responses

4. **Capacity Planning**:
   - Load Testing: k6/Gatling (baseline, 2x, 10x, breaking point) - mensal
   - Metrics: RPS capacity, Latency curves, Error rates, Resource utilization, Cost per 1k RPS
   - Forecasting: 3/6/12 months based on growth trends + marketing calendar
   - Auto-scaling: KEDA (event-driven), HPA (metrics), VPA (vertical), Cluster Autoscaler

ENTREGÁVEIS:
- dr_chaos/ package: backup workflows, restore runbooks, chaos experiments, capacity models
- Velero schedules + restore procedures documented + tested
- Temporal workflows para DR automation (idempotent, resumable, observable)
- LitmusChaos/ChaosMesh experiments: Pod, Network, IO, Time, Kernel, DNS, HTTP chaos
- Game Day Runbooks: Scenario, Hypothesis, Blast radius, Rollback plan, Communication plan
- Capacity Model: Spreadsheet/Notebook with projections, triggers, procurement lead times
- Cost Optimization: Rightsizing recommendations, Savings Plans/RI coverage, Spot instance strategy
- Status Page: Public (customers) + Internal (engineering) - automated from monitoring
```

---

## PROMPTS DE VALIDAÇÃO E TESTES

### Prompt V.1 - End-to-End Test Suite

```
Atue como um QA Engineer especialista em testes E2E, contract testing e chaos testing.
Crie suíte completa de validação pré-produção (obrigatório antes de ativar qualquer verba).

TESTES OBRIGATÓRIOS:

1. **Infrastructure Tests** (Terratest + Kitchen-Terraform):
   - VPC: Subnets, NAT, ALB, Security Groups, VPC Endpoints
   - EKS: Node groups, Addons, IRSA, Network Policies, Pod Security Standards
   - RDS: Multi-AZ, Encryption, Backup, Parameter Groups, Proxy
   - Redis: Cluster mode, Encryption, Auth, Backup
   - Kafka/MSK: Topics, Partitions, Replication, ACLs
   - IAM: Least privilege, Boundary policies, Access Analyzer findings

2. **API Contract Tests** (Pact + Schemathesis):
   - Consumer-driven contracts: Frontend ↔ API, Agents ↔ API, Webhooks ↔ API
   - Provider verification: CI gate, versioned contracts, backward compatibility
   - Property-based testing: Schemathesis (OpenAPI) → Fuzzing endpoints

3. **Integration Tests** (Testcontainers + pytest):
   - Payment flow: Checkout → Webhook → Order → CRM → CAPI → Analytics (todas gateways)
   - Attribution: UTM capture → Click ID persist → Lead → Sale → Revenue attribution
   - Agent conversation: Message → Router → Context → Agent → Response → CRM sync
   - Daily cycle: Ingestion → Validation → Context publish → Agent sync → Ads sync → Smoke test
   - Rollback: Context v1 → v2 (failure) → Rollback to v1 → Verify state

4. **Load & Performance Tests** (k6):
   - API: 10k RPS sustained, p99 < 200ms, error rate < 0.1%
   - Webhooks: 5k events/sec, processing latency < 500ms
   - Agents: 1000 concurrent conversations, p99 latency < 3s
   - Daily cycle: Complete in < 30min (ingestion + validation + publish + sync)
   - Database: Connection pool exhaustion, query latency under load

5. **Chaos Tests** (LitmusChaos):
   - Pod kill (api, worker, agent) → Recovery < 30s
   - Network partition (AZ) → Failover < 2min
   - DB primary failover → Write recovery < 10s
   - Redis failover → Cache recovery < 5s
   - Dependency down (Ads API, Gateway) → Graceful degradation

6. **Security Tests**:
   - SAST/DAST/SCA gates passing
   - Penetration test findings remediated (critical/high = 0)
   - Secrets scan: Zero findings in code, config, logs
   - RBAC: Matrix tested (each role → allowed/denied endpoints)
   - Data encryption: Verified at rest (RDS, Redis, S3) + transit (TLS 1.3)

7. **Compliance Tests**:
   - LGPD: DSR API functional (access, erase, portability), consent audit trail
   - PCI: No card data in logs/DB, SAQ completed, ASV scan passing
   - Retention: Automated purge working per table policy
   - Audit logs: Immutable, tamper-evident, queryable

CRITÉRIOS DE APROVAÇÃO (GO/NO-GO):
- [ ] 100% Critical/High security findings remediated
- [ ] 100% Infrastructure tests passing
- [ ] 100% Contract tests passing (backward compatible)
- [ ] 95%+ Integration tests passing
- [ ] Load test: p99 < SLA, error rate < 0.1% at 2x expected peak
- [ ] Chaos test: All experiments pass (auto-recovery within RTO)
- [ ] DR drill: Full region failover < 30min, data loss < RPO
- [ ] Compliance: LGPD DSR < 30min, PCI SAQ submitted, Audit logs verified
- [ ] Observability: All dashboards green, alerts firing correctly, runbooks linked
- [ ] Runbooks: All critical alerts have tested runbook < 15min MTTR

ENTREGÁVEIS:
- tests/ package: e2e, contract, integration, load, chaos, security, compliance
- CI/CD Pipeline: Stages (lint → unit → contract → integration → load → chaos → security → compliance)
- Test Report Dashboard: Historical trends, flaky tests, coverage, performance baselines
- Go/No-Go Checklist: Automated evaluation + Manual sign-off (Security, SRE, Product, Legal)
```

---

### Prompt V.2 - Production Readiness Review (PRR)

```
Atue como um Principal Engineer conduzindo Production Readiness Review (estilo Google/Amazon).
Gere checklist completo e documento de avaliação para lançamento em produção.

SEÇÕES DO PRR:

1. **Architecture & Design Review**
   - [ ] Architecture diagram atualizado (C4 model: Context, Container, Component, Code)
   - [ ] ADRs (Architecture Decision Records) para decisões críticas
   - [ ] Threat model (STRIDE) + Mitigações implementadas
   - [ ] Data flow diagram (LGPD Art. 30) + Classification (PII, PCI, Public)
   - [ ] Capacity model: Current vs Projected (3/6/12 months) + Headroom

2. **Operational Readiness**
   - [ ] Runbooks: 100% alertas críticos + 80% warning têm runbook testado
   - [ ] On-call: Rotation definida, escalation policy, handoff process
   - [ ] Deployment: Blue/Green ou Canary, Rollback < 5min, Feature flags
   - [ ] Change Management: Approval process, Emergency change, Freeze windows
   - [ ] Incident Process: Severity definitions, Communication, Post-mortem timeline

3. **Reliability & Resilience**
   - [ ] SLOs definidos por serviço (Availability, Latency, Quality, Freshness)
   - [ ] Error budgets: Alerting on burn rate (2%/5%/10% windows)
   - [ ] Dependency mapping: Critical path, Blast radius, Fallback behavior
   - [ ] Chaos engineering: Monthly game days, Continuous experiments in CI
   - [ ] DR: RPO/RTO documented, tested, automated, cross-region

4. **Security & Compliance**
   - [ ] Penetration test: Recent (< 90 days), Critical/High = 0
   - [ ] Vulnerability management: SLA by severity, Automated scanning
   - [ ] Secrets: Zero in code, Rotation automated, Access logged
   - [ ] LGPD: DSR API, Consent, Retention, DPIA, DPO, Breach notification
   - [ ] PCI: SAQ current, ASV scan passing, No card data in scope

5. **Observability**
   - [ ] Golden Signals: Latency, Traffic, Errors, Saturation (all services)
   - [ ] Business Metrics: Revenue, Conversion, CAC, ROAS, Margin (real-time)
   - [ ] Distributed Tracing: 100% error sampling, 10% success, Critical paths
   - [ ] Logs: Structured JSON, Correlation IDs, Retention (30d hot, 1yr cold)
   - [ ] Alerts: No paging on warnings, Actionable, Runbook linked, No flapping

6. **Data & Analytics**
   - [ ] Data Quality: Freshness, Completeness, Accuracy, Consistency checks
   - [ ] Attribution: CAPI/Offline validated, Deduplication < 0.1%, Revenue accuracy
   - [ ] Analytics Lake: Schema evolution, Partitioning, Query performance
   - [ ] ML Models: Versioned, Monitored (drift, performance), Shadow deployment
   - [ ] Privacy: PII minimization, Pseudonymization in analytics, Access controls

7. **Release Plan**
   - [ ] Rollout Strategy: Canary % → Ramp schedule → Full rollout criteria
   - [ ] Rollback Plan: Trigger conditions, Steps, Validation, Communication
   - [ ] Feature Flags: Kill switches (ads spend, agents, webhooks, new features)
   - [ ] Smoke Tests: Automated post-deploy, Critical user journeys
   - [ ] Communication: Stakeholder notification, Status page, Support briefing

SIGN-OFF NECESSÁRIO:
- [ ] Tech Lead / Principal Engineer
- [ ] Security Engineer
- [ ] SRE / Platform Lead
- [ ] Product Manager
- [ ] Legal / Compliance (LGPD, PCI)
- [ ] Finance (Cost approval, Revenue recognition)
- [ ] Support / Operations Manager

ENTREGÁVEIS:
- PRR Document (Markdown/Notion) com evidências linkadas
- Risk Register: Identified risks, Likelihood, Impact, Mitigation, Owner, Status
- Launch Checklist: Day -7, -3, -1, 0, +1, +7 activities with owners
- Rollback Decision Matrix: Criteria, Authority, Communication, Execution steps
- Post-Launch Monitoring Plan: 24h/7d/30d enhanced monitoring, Success criteria
```

---

## ORDEM DE EXECUÇÃO RECOMENDADA

```mermaid
graph TD
    P11[1.1 Infra Base] --> P12[1.2 API Core]
    P11 --> P13[1.3 Payment Orchestrator]
    P11 --> P14[1.4 Attribution/CAPI]
    
    P12 --> P21[2.1 Agent Framework]
    P13 --> P21
    P14 --> P21
    
    P21 --> P22[2.2 Daily Autonomous Cycle]
    P21 --> P23[2.3 Reactive Agents]
    P21 --> P24[2.4 Creative Agents]
    
    P22 --> P31[3.1 Ads Adapters]
    P23 --> P32[3.2 CRM Integration]
    P23 --> P33[3.3 WhatsApp Integration]
    
    P31 --> P41[4.1 Funnel Automation]
    P32 --> P41
    P33 --> P41
    P24 --> P42[4.2 A/B Testing]
    P22 --> P43[4.3 Lead Intelligence]
    
    P41 --> P51[5.1 Observability]
    P42 --> P51
    P43 --> P51
    P31 --> P52[5.2 Security/Compliance]
    P13 --> P52
    P14 --> P52
    
    P51 --> V1[V.1 E2E Tests]
    P52 --> V1
    P53[5.3 DR/Chaos] --> V1
    
    V1 --> V2[V.2 PRR Review]
    V2 --> PROD[PRODUCTION LAUNCH]
```

---

## ESTIMATIVA DE ESFORÇO (Pessoa-Semana)

| Fase | Prompts | Engenheiros | Semanas | Total Pessoa-Semana |
|------|---------|-------------|---------|---------------------|
| 1. Fundação | 4 | 3 | 3 | 36 |
| 2. Agentes Core | 4 | 4 | 4 | 64 |
| 3. Integrações Ads/CRM | 3 | 3 | 4 | 36 |
| 4. Automação Avançada | 3 | 3 | 4 | 36 |
| 5. Obs/Segurança/DR | 3 | 2 | 3 | 18 |
| Validação/PRR | 2 | 2 | 2 | 8 |
| **TOTAL** | **19** | **5-6** | **~18-20** | **~198** |

---

## PRÓXIMOS PASSOS IMEDIATOS

1. **Clone este repositório** e crie branches por prompt/feature
2. **Execute Prompt 1.1** → Provisiona infra base (Terraform + EKS)
3. **Execute Prompt 1.2** → API Core + DB migrations + Docker compose dev
4. **Execute Prompt 1.3** → Payment Orchestrator (comece com Asaas + Stripe sandbox)
5. **Execute Prompt 1.4** → Attribution pipeline (teste com Meta CAPI sandbox)
6. **Valide E2E**: Lead → UTM → Checkout → Pagamento → CAPI → CRM → Analytics
7. **Só então** prossiga para Agentes (Fase 2)

---

*Documento vivo - Cada prompt gera código versionado. Atualize este guia conforme decisões de arquitetura.*