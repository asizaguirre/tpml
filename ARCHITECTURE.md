# Arquitetura Completa - Plataforma de Tráfego Pago Multi-Canal com Agentes IA Autônomos

> **Versão:** 1.0 | **Data:** 2026-11-19 | **Status:** Produção

---

## 1. Visão Geral da Arquitetura

### 1.1 Princípios Fundamentais

| Princípio | Descrição |
|-----------|-----------|
| **Dual-Velocity** | Ciclo diário autônomo (descoberta/otimização) + Tempo real reativo (vendas/atendimento) |
| **Guardrails Obrigatórios** | Hard limits em preço, verba, margem, variação - rollback por versão |
| **Context-Versioning** | Estado global versionado (context_version) consumido por todos agentes |
| **Server-First Attribution** | CAPI/Offline Conversions com deduplicação + receita real pós-pagamento |
| **Agent-as-Code** | Agentes versionados, testados em sandbox, deploy via CI/CD |

### 1.2 Diagrama de Arquitetura Geral (Mermaid)

```mermaid
graph TB
    subgraph "CAMADA 1: INGESTÃO DE DADOS E DESCOBERTA"
        Scout[🤖 Agente Scout<br/>Trends, Search Volume, CPC,<br/>Concorrência, Social Listening]
        Validator[🤖 Agente Validador<br/>Margem Líquida, CAC Projetado,<br/>Demanda Real, LTV Estimado]
        Architect[🤖 Agente Arquiteto<br/>Cria novos agentes especialistas<br/>via template validado + sandbox]
    end

    subgraph "CAMADA 2: ORQUESTRAÇÃO E CONTEXTO"
        Maestro[🎭 Agente Maestro<br/>Estado Global Versionado<br/>Catálogo, Preços, Scripts, Regras]
        ContextStore[(Context Store<br/>Redis + PostgreSQL<br/>Versioned Snapshots)]
        ConfigStore[(Config Store<br/>Feature Flags, Guardrails,<br/>Hard Limits, Rollback Points)]
    end

    subgraph "CAMADA 3: EXECUÇÃO TEMPO REAL (REATIVA)"
        SalesAgents[🤖 Agentes de Venda<br/>WhatsApp, Instagram, Email,<br/>Chat Web, Telegram]
        MediaAgents[🤖 Agentes de Mídia<br/>Google, Meta, TikTok, LinkedIn,<br/>Programmatic DSP]
        CreativeAgents[🤖 Agentes Criativos<br/>Copy, Image, Video Scripts,<br/>Angles por Canal]
        SupportAgents[🤖 Agentes Suporte<br/>Qualificação, Objeções,<br/>Pós-venda, Upsell]
    end

    subgraph "CAMADA 4: INFRAESTRUTURA CORE"
        API[API Gateway<br/>Kong/Traefik + Rate Limit]
        Payments[Payment Orchestrator<br/>Stripe, Mercado Pago, Asaas,<br/>PIX, Boleto, Split, Affiliate]
        CRM[CRM Hub<br/>Kommo/HubSpot/Pipedrive<br/>+ Custom Fields]
        Analytics[Analytics Lake<br/>ClickHouse + PostgreSQL<br/>Attribution + Revenue]
    end

    subgraph "CAMADA 5: PLATAFORMAS DE ANÚNCIOS"
        GoogleAds[Google Ads API<br/>CAPI + Offline Conversions]
        MetaAds[Meta CAPI<br/>Events API + Deduplication]
        TikTokAds[TikTok Events API<br/>Web Events + Offline]
        LinkedInAds[LinkedIn CAPI<br/>Conversion API]
        Programmatic[DSP/RTB<br/>Amazon, Microsoft, Criteo]
    end

    subgraph "CAMADA 6: OBSERVABILIDADE E GOVERNANÇA"
        Observability[Observabilidade<br/>Grafana + Loki + Tempo<br/>Alertas PagerDuty/Slack]
        Audit[Auditoria & Compliance<br/>LGPD, Políticas Ads,<br/>Financial Audit Trail]
        Guardrails[Guardrails Engine<br/>Hard Limits + Auto-Rollback<br/>Circuit Breakers]
    end

    %% Fluxos Principais
    Scout -->|Sinais Diários| Validator
    Validator -->|Ofertas Validadas| Architect
    Architect -->|Novos Agentes| ContextStore
    Validator -->|Atualiza Catálogo| Maestro
    Maestro -->|context_version| ContextStore
    ContextStore -->|Consumo Read-Only| SalesAgents
    ContextStore -->|Consumo Read-Only| MediaAgents
    ContextStore -->|Consumo Read-Only| CreativeAgents
    ContextStore -->|Consumo Read-Only| SupportAgents
    
    SalesAgents -->|Leads Qualificados| CRM
    SalesAgents -->|Pagamentos| Payments
    Payments -->|Webhooks Confirmados| CRM
    Payments -->|Receita Real| Analytics
    CRM -->|Eventos Server-Side| GoogleAds
    CRM -->|Eventos Server-Side| MetaAds
    CRM -->|Eventos Server-Side| TikTokAds
    CRM -->|Eventos Server-Side| LinkedInAds
    Analytics -->|Attribution + ROAS| MediaAgents
    MediaAgents -->|Otimização Lances/Orçamento| GoogleAds
    MediaAgents -->|Otimização Lances/Orçamento| MetaAds
    
    Guardrails -.->|Hard Limits| SalesAgents
    Guardrails -.->|Hard Limits| MediaAgents
    Guardrails -.->|Hard Limits| Architect
    Observability -->|Métricas/Alertas| All
    Audit -->|Compliance| All
```

---

## 2. Fluxo de Pagamento e Entrega (End-to-End)

### 2.1 Fluxo Detalhado

```mermaid
sequenceDiagram
    participant Lead
    participant Agent as Agente Vendas
    participant PayOrch as Payment Orchestrator
    participant Gateway as Gateway (Stripe/MP/Asaas)
    participant CRM
    participant Access as Entrega/Acesso
    participant Analytics
    participant Ads as Plataformas Ads

    Lead->>Agent: Inicia conversa / Clica anúncio
    Agent->>Agent: Captura UTM + Click IDs (gclid, fbclid, ttclid)
    Agent->>CRM: Cria/Atualiza Lead (UTMs + Click IDs persistidos)
    Agent->>Lead: Diagnóstico + Apresentação Oferta (context_version)
    Lead->>Agent: Aceita proposta
    Agent->>PayOrch: Solicita Checkout (produto, preço, split rules)
    PayOrch->>Gateway: Cria Payment Intent / Checkout Session
    Gateway-->>PayOrch: Checkout URL / PIX Code / Boleto
    PayOrch-->>Agent: Link pagamento / QR Code PIX
    Agent->>Lead: Envia instruções pagamento
    
    alt Pagamento Aprovado
        Gateway->>PayOrch: Webhook payment.succeeded
        PayOrch->>PayOrch: Valida assinatura + idempotência
        PayOrch->>CRM: Atualiza Deal = WON + Revenue Real
        PayOrch->>Access: Libera acesso (curso, área membros, download, agendamento)
        PayOrch->>Analytics: Evento purchase + revenue_real + margin
        PayOrch->>Ads: Envia Offline Conversion / CAPI (deduplicado)
        Access->>Lead: Entrega produto/acesso + onboarding
    else Pagamento Falhou/Estorno
        Gateway->>PayOrch: Webhook payment.failed / chargeback
        PayOrch->>CRM: Atualiza Deal = LOST / Dispute
        PayOrch->>Agent: Notifica para retentativa / suporte
        PayOrch->>Analytics: Evento payment_failed / refund
    end
```

### 2.2 Regras de Split e Comissão

```yaml
# split_rules.yaml - Versionado no Config Store
split_rules:
  - product_id: "curso_avancado"
    rules:
      - type: "affiliate"
        condition: "utm_source=affiliate"
        percentage: 30%
        max_amount: null
        recipient: "affiliate_account_id"
      - type: "platform_fee"
        percentage: 2.9% + 0.30
        recipient: "gateway"
      - type: "tax_estimate"
        percentage: 8.5%  # Simples Nacional estimado
        recipient: "tax_reserve"
      - type: "net_revenue"
        recipient: "main_account"
  
  - product_id: "mentoria_vip"
    rules:
      - type: "closer_commission"
        condition: "closer_id != null"
        percentage: 15%
      - type: "setter_commission"
        condition: "setter_id != null"
        percentage: 5%
      - type: "platform_fee"
        percentage: 3.49% + 0.39
      - type: "tax_estimate"
        percentage: 8.5%
      - type: "net_revenue"
```

### 2.3 Tratamento de Falhas e Estornos

| Cenário | Ação Automática | SLA | Notificação |
|---------|-----------------|-----|-------------|
| Cartão recusado | Retry 3x (24h, 48h, 72h) + oferta PIX | 72h | WhatsApp + Email |
| PIX expirado | Gera novo código + lembrete | 30min | WhatsApp |
| Boleto não pago | Vencimento + 3 dias + renegociação | 10 dias | WhatsApp + Email |
| Chargeback | Contestação automática (evidências) | 7 dias | Slack + Email Jurídico |
| Estorno parcial | Ajuste comissão afiliado/closer | Imediato | Dashboard Financeiro |
| Gateway indisponível | Fallback para gateway secundário | < 5s | PagerDuty |

---

## 3. Padronização de UTMs e Captura de Atribuição

### 3.1 Naming Convention Obrigatória

```typescript
// utm_schema.ts - Validação em runtime
interface UTMParams {
  // Obrigatórios
  utm_source: string;      // google, meta, tiktok, linkedin, email, organic, referral, affiliate
  utm_medium: string;      // cpc, cpm, video, display, shopping, affiliate, email, organic
  utm_campaign: string;    // formato: {produto}_{objetivo}_{público}_{data}_v{versao}
                           // ex: curso_avancado_vendas_empreendedores_202611_v3
  
  // Recomendados
  utm_content?: string;    // creative_id | angle_id | format_id | placement_id
  utm_term?: string;       // keyword | audience_id | interest_cluster
  
  // Custom (Internos)
  utm_agent?: string;      // agent_id que originou
  utm_funnel?: string;     // funnel_step: discovery, consideration, decision, retention
  utm_version?: string;    // context_version no momento do clique
}

// Click IDs por Plataforma
interface ClickIDs {
  gclid?: string;      // Google Ads
  fbclid?: string;     // Meta Ads
  ttclid?: string;     // TikTok Ads
  li_fat_id?: string;  // LinkedIn Ads
  msclkid?: string;    // Microsoft/Bing Ads
  twclid?: string;     // Twitter/X Ads
  pin_id?: string;     // Pinterest
  epik?: string;       // Amazon Ads
  dclid?: string;      // Display & Video 360 (DV360)
}
```

### 3.2 Captura e Persistência (Edge + Server)

```typescript
// middleware/attribution.ts
export async function captureAttribution(request: Request, response: Response) {
  const utms = extractUTMs(request.url);
  const clickIDs = extractClickIDs(request.url, request.headers);
  const fingerprint = generateFingerprint(request);
  
  // 1. Cookie de primeira parte (1 ano)
  setCookie(response, 'attribution', {
    utms,
    clickIDs,
    first_touch: new Date().toISOString(),
    fingerprint,
    version: '1.0'
  }, { maxAge: 365 * 24 * 60 * 60, sameSite: 'lax', secure: true });
  
  // 2. Session Storage (backup)
  request.session.attribution = { utms, clickIDs, fingerprint };
  
  // 3. Persistência no Lead (CRM) - Upsert por fingerprint/email/phone
  await crm.upsertLead({
    email: request.body.email,
    phone: request.body.phone,
    fingerprint,
    attribution: { utms, clickIDs, context_version: getCurrentContextVersion() },
    touchpoints: { 
      first: { ...utms, ...clickIDs, timestamp: new Date() },
      last: { ...utms, ...clickIDs, timestamp: new Date() }
    }
  });
  
  // 4. Evento para Analytics Lake (ClickHouse)
  await analytics.track('attribution_captured', {
    fingerprint,
    utms,
    clickIDs,
    page: request.url,
    referrer: request.headers.referer,
    user_agent: request.headers['user-agent'],
    timestamp: new Date()
  });
}
```

### 3.3 Deduplicação de Conversões (Server-Side)

```typescript
// services/deduplication.ts
interface ConversionEvent {
  event_id: string;           // UUID único por evento
  event_name: 'purchase' | 'lead' | 'signup' | 'add_to_cart';
  event_time: number;         // Unix timestamp
  user_data: UserData;        // Email, phone, click_ids hasheados
  custom_data: CustomData;    // Value, currency, product_id, margin
  event_source_url: string;
  action_source: 'website' | 'app' | 'offline' | 'phone';
}

class DeduplicationEngine {
  private redis: Redis;
  private ttl = 60 * 60 * 24 * 7; // 7 dias
  
  async deduplicate(event: ConversionEvent): Promise<{ send: boolean; reason?: string }> {
    const dedupKey = `dedup:${event.event_name}:${event.user_data.email_hash}:${event.custom_data.product_id}:${event.event_time}`;
    
    // Verifica se já processamos este evento
    const exists = await this.redis.exists(dedupKey);
    if (exists) {
      return { send: false, reason: 'duplicate_event' };
    }
    
    // Verifica janela de atribuição (ex: 7 dias pós-clique)
    const attribution = await this.getAttribution(event.user_data);
    if (!attribution || !this.isWithinAttributionWindow(attribution, event.event_time)) {
      return { send: false, reason: 'outside_attribution_window' };
    }
    
    // Marca como processado
    await this.redis.setex(dedupKey, this.ttl, '1');
    return { send: true };
  }
  
  async sendToPlatforms(event: ConversionEvent, platforms: Platform[]) {
    const results = await Promise.allSettled(
      platforms.map(p => this.sendToPlatform(p, event))
    );
    
    // Log resultados para auditoria
    await this.auditLog(event, results);
    return results;
  }
}
```

---

## 4. Eventos Server-Side (CAPI / Offline Conversions)

### 4.1 Arquitetura de Envio Unificado

```mermaid
graph LR
    subgraph "Event Sources"
        CRM[CRM Webhooks]
        Payments[Payment Webhooks]
        Agents[Agent Actions]
        Manual[Manual Upload]
    end
    
    subgraph "Processing Pipeline"
        Normalizer[Event Normalizer<br/>Schema Validation]
        Enricher[Data Enricher<br/>+ Margin + LTV + Attribution]
        Dedupe[Deduplication Engine<br/>Event ID + User Hash]
        Router[Platform Router<br/>Per-platform Payload]
    end
    
    subgraph "Platform Adapters"
        GoogleAdapter[Google Ads API<br/>Enhanced Conversions]
        MetaAdapter[Meta CAPI<br/>Events API v22+]
        TikTokAdapter[TikTok Events API<br/>Web + Offline]
        LinkedInAdapter[LinkedIn CAPI<br/>Conversion API]
        DSPAdapter[DSP/RTB APIs<br/>Amazon, Criteo, etc]
    end
    
    subgraph "Observability"
        Metrics[Metrics: sent, failed, deduped, latency]
        Alerts[Alerts: failure rate > 1%, latency > 5s]
        Audit[Audit Trail: all events + responses]
    end
    
    CRM --> Normalizer
    Payments --> Normalizer
    Agents --> Normalizer
    Manual --> Normalizer
    
    Normalizer --> Enricher --> Dedupe --> Router
    
    Router --> GoogleAdapter
    Router --> MetaAdapter
    Router --> TikTokAdapter
    Router --> LinkedInAdapter
    Router --> DSPAdapter
    
    GoogleAdapter --> Metrics
    MetaAdapter --> Metrics
    TikTokAdapter --> Metrics
    LinkedInAdapter --> Metrics
    DSPAdapter --> Metrics
    
    Metrics --> Alerts
    Router --> Audit
```

### 4.2 Payloads por Plataforma (Exemplos)

#### Google Ads - Enhanced Conversions
```json
{
  "conversions": [{
    "gclid": "TeSter123ClidValue",
    "conversion_action": "customers/123/conversionActions/456",
    "conversion_date_time": "2026-11-19T14:30:00-03:00",
    "conversion_value": 29700,
    "currency_code": "BRL",
    "order_id": "ord_abc123",
    "enhanced_conversions": {
      "hashed_email": "sha256_hash",
      "hashed_phone": "sha256_hash",
      "hashed_first_name": "sha256_hash",
      "hashed_last_name": "sha256_hash"
    },
    "custom_variables": {
      "margin": 18500,
      "product_id": "curso_avancado",
      "context_version": "v2026.11.19.3"
    }
  }]
}
```

#### Meta CAPI - Purchase com Valor Real
```json
{
  "data": [{
    "event_name": "Purchase",
    "event_time": 1732036200,
    "event_id": "evt_abc123_unique",
    "event_source_url": "https://dominio.com/obrigado?utm_source=meta...",
    "action_source": "website",
    "user_data": {
      "em": ["sha256_email"],
      "ph": ["sha256_phone"],
      "fn": ["sha256_first_name"],
      "ln": ["sha256_last_name"],
      "ct": "BR",
      "client_ip_address": "192.168.1.1",
      "client_user_agent": "Mozilla/5.0...",
      "fbc": "fb.1.123456789.abcdef",
      "fbp": "fb.1.123456789.abcdef"
    },
    "custom_data": {
      "currency": "BRL",
      "value": 297.00,
      "content_ids": ["curso_avancado"],
      "content_type": "product",
      "num_items": 1,
      "predicted_ltv": 850.00,
      "margin": 185.00
    }
  }],
  "test_event_code": "TEST12345"
}
```

#### TikTok Events API
```json
{
  "event": "CompletePayment",
  "event_id": "evt_abc123_unique",
  "event_time": 1732036200,
  "context": {
    "ad": { "callback": "ttclid_value" },
    "page": { "url": "https://dominio.com/obrigado", "referrer": "https://tiktok.com" },
    "user": {
      "ip": "192.168.1.1",
      "user_agent": "Mozilla/5.0...",
      "email": "sha256_hash",
      "phone": "sha256_hash"
    }
  },
  "properties": {
    "currency": "BRL",
    "value": 297.00,
    "content_id": "curso_avancado",
    "content_type": "product",
    "quantity": 1,
    "margin": 185.00,
    "predicted_ltv": 850.00
  }
}
```

### 4.3 Envio de Receita e Margem Real (Pós-Pagamento)

```typescript
// services/revenue-attribution.ts
interface RevenueEvent {
  order_id: string;
  product_id: string;
  gross_revenue: number;      // Valor bruto pago
  net_revenue: number;        // Após taxas gateway
  margin: number;             // Após custos variáveis (produto, entrega, impostos, comissões)
  cac_estimated: number;      // CAC projetado para esta venda
  roi: number;                // (margin - cac) / cac
  attribution: AttributionData;
  context_version: string;
}

async function processRevenueEvent(event: RevenueEvent) {
  // 1. Persiste no Analytics Lake
  await clickhouse.insert('revenue_events', event);
  
  // 2. Atualiza métricas agregadas por campanha/canal
  await updateCampaignMetrics(event.attribution.utm_campaign, {
    revenue: event.gross_revenue,
    margin: event.margin,
    orders: 1,
    cac: event.cac_estimated
  });
  
  // 3. Envia para plataformas com valor REAL (não estimado)
  const conversionEvent = buildConversionEvent(event);
  await deduplicationEngine.sendToPlatforms(conversionEvent, [
    'google', 'meta', 'tiktok', 'linkedin'
  ]);
  
  // 4. Dispara alertas se margem abaixo do guardrail
  if (event.margin < getGuardrail('min_margin_per_product')[event.product_id]) {
    await alerting.send('MARGIN_BELOW_GUARDRAIL', {
      product: event.product_id,
      margin: event.margin,
      threshold: getGuardrail('min_margin_per_product')[event.product_id],
      order_id: event.order_id
    });
  }
  
  // 5. Atualiza orçamento diário dos agentes de mídia
  await mediaBudgetController.updateDailyBudget(event);
}
```

---

## 5. Sistema de Agentes - Dual Velocity

### 5.1 Plano de Execução Diária (Autônomo - 06:00 BRT)

```mermaid
graph TD
    Scheduler[Cron: 06:00 BRT Daily] --> Scout
    Scout -->|Raw Signals| RawStore[(Raw Signals Store)]
    RawStore --> Validator
    Validator -->|Validated Opportunities| OpportunityStore[(Opportunity Store)]
    OpportunityStore --> Architect
    Architect -->|New Agent Specs| Sandbox[Sandbox Environment]
    Sandbox -->|Test Results| Architect
    Architect -->|Approved Agents| AgentRegistry[Agent Registry v{N+1}]
    OpportunityStore --> Maestro
    Maestro -->|Updated Context| ContextStore[Context Store v{N+1}]
    ContextStore -->|Broadcast| AllAgents[All Reactive Agents]
    
    style Scheduler fill:#f9f,stroke:#333
    style Scout fill:#bbf,stroke:#333
    style Validator fill:#bfb,stroke:#333
    style Architect fill:#fbf,stroke:#333
    style Maestro fill:#ffb,stroke:#333
```

#### 5.1.1 Agente Scout - Coleta de Sinais

```python
# agents/scout.py
class ScoutAgent:
    """Coleta sinais de demanda, concorrência e oportunidades diariamente"""
    
    SIGNALS = {
        'search_trends': ['Google Trends', 'Semrush', 'Ahrefs', 'Ubersuggest'],
        'social_listening': ['Brandwatch', 'BuzzSumo', 'Native APIs'],
        'ad_intelligence': ['Meta Ad Library', 'Google Ads Transparency', 'TikTok Creative Center'],
        'marketplace': ['Amazon Best Sellers', 'Hotmart', 'Eduzz', 'Kiwify', 'Monetizze'],
        'competitor_tracking': ['SimilarWeb', 'BuiltWith', 'Wappalyzer'],
        'internal': ['CRM Pipeline', 'Revenue Analytics', 'Support Tickets', 'NPS']
    }
    
    async def run_daily(self) -> ScoutReport:
        signals = await self.collect_all_signals()
        opportunities = await self.analyze_opportunities(signals)
        
        return ScoutReport(
            timestamp=datetime.now(BRT),
            signals_collected=signals,
            opportunities=opportunities,
            new_niches=self.identify_new_niches(opportunities),
            declining_products=self.identify_declining(opportunities),
            context_version=await self.get_current_context_version()
        )
    
    async def collect_all_signals(self) -> Dict[str, List[Signal]]:
        tasks = [
            self.collect_search_trends(),
            self.collect_social_signals(),
            self.collect_ad_intelligence(),
            self.collect_marketplace_data(),
            self.collect_competitor_data(),
            self.collect_internal_metrics()
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return self.merge_signals(results)
```

#### 5.1.2 Agente Validador - Critérios de Rentabilidade

```python
# agents/validator.py
class ValidatorAgent:
    """Valida se produto/oferta atende critérios de margem e demanda"""
    
    GUARDRAILS = {
        'min_net_margin_pct': 25,        # Margem líquida mínima %
        'min_net_margin_abs': 50,        # Margem líquida mínima BRL
        'max_cac_payback_days': 30,      # Payback do CAC
        'min_conversion_rate': 0.02,     # 2% taxa conversão lead->venda
        'min_lead_quality_score': 60,    # Score 0-100
        'max_daily_budget_pct': 0.15,    # Max 15% verba diária em teste
        'max_price_variation_pct': 20,   # Max 20% variação preço
        'min_ltv_cac_ratio': 3.0         # LTV/CAC mínimo
    }
    
    async def validate(self, opportunity: Opportunity) -> ValidationResult:
        # 1. Calcula margem líquida real
        margin = await self.calculate_net_margin(opportunity)
        
        # 2. Estima CAC baseado em dados históricos por canal
        cac = await self.estimate_cac(opportunity)
        
        # 3. Projeta LTV baseado em coorte similar
        ltv = await self.project_ltv(opportunity)
        
        # 4. Verifica demanda (volume busca, taxa resposta, etc)
        demand = await self.assess_demand(opportunity)
        
        # 5. Aplica guardrails
        checks = {
            'margin_pct': margin.pct >= self.GUARDRAILS['min_net_margin_pct'],
            'margin_abs': margin.abs >= self.GUARDRAILS['min_net_margin_abs'],
            'cac_payback': cac.payback_days <= self.GUARDRAILS['max_cac_payback_days'],
            'conversion': demand.conversion_rate >= self.GUARDRAILS['min_conversion_rate'],
            'lead_quality': demand.quality_score >= self.GUARDRAILS['min_lead_quality_score'],
            'ltv_cac': ltv / cac.value >= self.GUARDRAILS['min_ltv_cac_ratio']
        }
        
        passed = all(checks.values())
        
        return ValidationResult(
            opportunity_id=opportunity.id,
            passed=passed,
            checks=checks,
            margin=margin,
            cac=cac,
            ltv=ltv,
            demand=demand,
            recommended_action='promote' if passed else 'reject',
            context_version=await self.get_current_context_version()
        )
```

#### 5.1.3 Agente Arquiteto - Criação de Novos Agentes

```python
# agents/architect.py
class ArchitectAgent:
    """Cria novos agentes especialistas a partir de templates validados"""
    
    AGENT_TEMPLATES = {
        'sales_specialist': 'templates/sales_specialist.yaml',
        'media_buyer': 'templates/media_buyer.yaml',
        'creative_writer': 'templates/creative_writer.yaml',
        'support_agent': 'templates/support_agent.yaml',
        'niche_researcher': 'templates/niche_researcher.yaml'
    }
    
    async def create_agent(self, niche: ValidatedNiche) -> AgentSpec:
        # 1. Seleciona template apropriado
        template = self.select_template(niche.category)
        
        # 2. Gera especificação customizada
        spec = AgentSpec(
            id=f"agent_{niche.slug}_{datetime.now():%Y%m%d_%H%M}",
            name=f"{niche.name} Specialist",
            type=niche.agent_type,
            version="1.0.0",
            system_prompt=self.render_prompt(template, niche),
            tools=self.select_tools(niche),
            guardrails=self.build_guardrails(niche),
            knowledge_base=self.build_knowledge_base(niche),
            test_cases=self.generate_test_cases(niche)
        )
        
        # 3. Valida em sandbox
        sandbox_result = await self.test_in_sandbox(spec, niche.test_scenarios)
        
        if not sandbox_result.passed:
            raise AgentCreationError(f"Sandbox failed: {sandbox_result.failures}")
        
        # 4. Registra no registry com versionamento
        await self.registry.register(spec)
        
        # 5. Notifica Maestro para atualizar contexto
        await self.maestro.notify_new_agent(spec)
        
        return spec
    
    def render_prompt(self, template: Template, niche: Niche) -> str:
        return template.render(
            niche_name=niche.name,
            niche_pain_points=niche.pain_points,
            niche_desires=niche.desires,
            product_benefits=niche.product_benefits,
            objections=niche.common_objections,
            proof_elements=niche.proof_elements,
            pricing_anchors=niche.pricing_anchors,
            competitive_advantages=niche.advantages,
            tone_of_voice=niche.tone_profile,
            guardrails=self.GUARDRAILS
        )
```

#### 5.1.4 Agente Maestro - Gestão de Contexto Global

```python
# agents/maestro.py
class MaestroAgent:
    """Orquestra o estado global versionado do negócio"""
    
    async def update_context(self, validated_opportunities: List[ValidationResult]) -> ContextVersion:
        current = await self.context_store.get_latest()
        
        # 1. Atualiza catálogo ativo
        active_catalog = self.update_catalog(current.catalog, validated_opportunities)
        
        # 2. Recalcula preços e ancoragens
        pricing = self.recalculate_pricing(active_catalog, validated_opportunities)
        
        # 3. Atualiza scripts de vendas por canal
        scripts = self.update_sales_scripts(active_catalog, pricing)
        
        # 4. Atualiza ângulos criativos por plataforma
        creative_angles = self.update_creative_angles(active_catalog)
        
        # 5. Atualiza regras de pagamento e split
        payment_rules = self.update_payment_rules(active_catalog)
        
        # 6. Atualiza parâmetros de campanha
        campaign_params = self.update_campaign_params(active_catalog)
        
        # 7. Cria nova versão
        new_version = ContextVersion(
            version=f"v{datetime.now():%Y.%m.%d}.{current.patch + 1}",
            timestamp=datetime.now(BRT),
            catalog=active_catalog,
            pricing=pricing,
            scripts=scripts,
            creative_angles=creative_angles,
            payment_rules=payment_rules,
            campaign_params=campaign_params,
            guardrails=current.guardrails,  # Guardrails mudam raramente
            changelog=self.generate_changelog(current, {
                'catalog': active_catalog,
                'pricing': pricing,
                'scripts': scripts,
                'creative_angles': creative_angles,
                'payment_rules': payment_rules,
                'campaign_params': campaign_params
            })
        )
        
        # 8. Persiste e publica
        await self.context_store.save(new_version)
        await self.event_bus.publish('context.updated', new_version)
        
        return new_version
```

---

## 6. Agentes Reativos - Tempo Real (Baixa Latência)

### 6.1 Arquitetura de Atendimento

```mermaid
sequenceDiagram
    participant Lead
    participant Gateway as API Gateway
    participant Router as Agent Router
    participant Context as Context Store (Read)
    participant Agent as Agente Especialista
    participant CRM
    participant Payments
    participant Analytics
    
    Lead->>Gateway: Mensagem (WhatsApp/Insta/Chat)
    Gateway->>Router: Roteia por canal + intenção
    Router->>Context: Busca context_version (cached)
    Context-->>Router: Contexto atual (v2026.11.19.3)
    Router->>Agent: Contexto + Histórico Lead + Mensagem
    Agent->>Agent: Processa com system_prompt versionado
    Agent-->>Router: Resposta + Ações (tags, qualificação, oferta)
    Router->>CRM: Atualiza Lead (stage, score, tags)
    Router->>Lead: Envia resposta
    
    alt Lead Aceita Oferta
        Router->>Payments: Cria Checkout
        Payments-->>Router: Link/QR Code
        Router->>Lead: Envia pagamento
    end
    
    Router->>Analytics: Evento conversa (latência, sentimento, outcome)
```

### 6.2 Tipos de Agentes Reativos

| Agente | Canal | Especialidade | Latência Alvo |
|--------|-------|---------------|---------------|
| **Closer WhatsApp** | WhatsApp Business API | Venda consultiva, objeções, fechamento | < 3s |
| **Setter Instagram** | Instagram DM API | Qualificação, agendamento, lead magnet | < 2s |
| **Email Nurture** | SMTP/SendGrid | Sequências, recuperação carrinho | < 5s |
| **Chat Web** | WebSocket | Venda direta, FAQ, upsell | < 1s |
| **Telegram Bot** | Bot API | Comunidade, suporte, vendas | < 2s |
| **Media Buyer** | Ads APIs | Ajuste lances, orçamento, pausar/ativar | < 10s |
| **Creative Generator** | Async Queue | Copies, imagens, roteiros vídeo | < 30s |
| **Support Agent** | Multi-canal | Pós-venda, reembolso, técnico | < 5s |

### 6.3 Sistema de Prompts Versionados

```yaml
# prompts/closer_whatsapp_v2026.11.19.3.yaml
agent:
  id: "closer_whatsapp"
  version: "2026.11.19.3"
  model: "claude-3-5-sonnet-20241022"
  temperature: 0.7
  max_tokens: 500
  
system_prompt: |
  Você é um especialista em vendas consultivas para {{niche_name}}.
  
  CONTEXTO ATUAL (v{{context_version}}):
  - Produto em destaque: {{active_product.name}} - R$ {{active_product.price}}
  - Principais benefícios: {{active_product.benefits | join(', ')}}
  - Objeções comuns e respostas: {{objections | to_json}}
  - Provas sociais disponíveis: {{proofs | join('; ')}}
  - Condições de pagamento: {{payment_conditions}}
  - Garantia: {{guarantee}}
  
  REGRAS DE OURO (NUNCA VIOLE):
  1. SEMPRE faça diagnóstico antes de ofertar (máx 3 perguntas curtas)
  2. NUNCA mencione preço antes de conectar benefício à dor
  3. USE linguagem natural: frases curtas, uma ideia por mensagem
  4. EVITE: "Como posso ajudar?", listas numeradas, robês corporativos
  5. SE lead mandar áudio, responda em texto curto (não transcreva)
  6. ANOTE tags no CRM: interesse, objeção, temperatura, budget
  
  FLUXO PERSUASIVO:
  1. Gancho contextual → 2. Pergunta diagnóstico → 3. Conexão dor-benefício 
  4. Prova social → 5. Oferta contextualizada → 6. Fechamento assumido
  
  GUARDRAILS:
  - Preço fixo: R$ {{active_product.price}} (variação máx {{guardrails.max_price_variation_pct}}%)
  - Desconto máx: {{guardrails.max_discount_pct}}% apenas se autorizado
  - Parcelamento: até {{guardrails.max_installments}}x sem juros
  - Não prometa resultados não comprovados
  
tools:
  - create_checkout
  - update_crm_tags
  - schedule_followup
  - send_proof
  - calculate_roi
  - check_availability
```

---

## 7. Stack Tecnológico Recomendado

### 7.1 Core Infrastructure

| Camada | Tecnologia | Justificativa |
|--------|------------|---------------|
| **API Gateway** | Kong / Traefik | Rate limiting, auth, observabilidade nativa |
| **Service Mesh** | Istio / Linkerd | mTLS, retry, circuit breaker, canary |
| **Orquestração** | Kubernetes (EKS/GKE) | Auto-scaling, self-healing, multi-AZ |
| **Message Queue** | NATS JetStream / Redis Streams | Baixa latência, persistência, replay |
| **Cache** | Redis Cluster | Sub-ms latency, pub/sub, distributed locks |
| **Database (OLTP)** | PostgreSQL 16 + PgBouncer | ACID, JSONB, extensões, maduro |
| **Database (OLAP)** | ClickHouse | Analytics bilhões de eventos, compressão |
| **Time Series** | TimescaleDB / VictoriaMetrics | Métricas infra + business |
| **Search** | Elasticsearch / Meilisearch | Logs, auditoria, busca textual |
| **Object Storage** | S3 (MinIO on-prem / AWS) | Assets criativos, backups, data lake |

### 7.2 AI/ML Stack

| Componente | Tecnologia | Uso |
|------------|------------|-----|
| **LLM Gateway** | LiteLLM / Portkey | Roteamento, fallback, caching, costs |
| **Primary LLM** | Claude 3.5 Sonnet / Opus | Agentes complexos, reasoning |
| **Fast LLM** | Claude 3.5 Haiku / GPT-4o-mini | Agentes reativos, classificação |
| **Embeddings** | text-embedding-3-large / Cohere | RAG, busca semântica, clustering |
| **Vector DB** | Qdrant / Pinecone | Knowledge base agentes |
| **Orquestração** | LangGraph / Custom | Workflows multi-agente, stateful |
| **Evaluation** | LangSmith / Custom | Testes regressão, quality gates |
| **Fine-tuning** | OpenAI / Together / Unsloth | Modelos especializados por nicho |

### 7.3 Integrações Externas

| Categoria | APIs / SDKs |
|-----------|-------------|
| **Pagamentos BR** | Mercado Pago, Asaas, PagSeguro, Gerencianet, Stark Bank, Banco Inter |
| **Pagamentos Global** | Stripe, Paddle, Lemon Squeezy, PayPal |
| **CRM** | Kommo (AmoCRM), HubSpot, Pipedrive, Close, Attio |
| **WhatsApp** | Meta WhatsApp Business API (Cloud API), Zenvia, Take Blip |
| **Email** | SendGrid, Mailgun, Resend, Amazon SES |
| **Ads - Google** | Google Ads API v17+, GA4 Admin API, DV360 API |
| **Ads - Meta** | Marketing API v22+, CAPI, Business Manager API |
| **Ads - TikTok** | TikTok Marketing API, Events API |
| **Ads - LinkedIn** | Marketing API, Conversion API |
| **Ads - Programmatic** | Amazon DSP, Criteo, The Trade Desk, DV360 |
| **Analytics** | GA4, Mixpanel, Amplitude, PostHog, Custom ClickHouse |
| **Monitoring** | Grafana Cloud, Datadog, Sentry, PagerDuty |

---

## 8. Esquema de Banco de Dados (Principais Tabelas)

```sql
-- context_versions: Estado global versionado
CREATE TABLE context_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    version VARCHAR(50) UNIQUE NOT NULL,  -- v2026.11.19.3
    catalog JSONB NOT NULL,               -- Produtos ativos, preços, benefícios
    pricing JSONB NOT NULL,               -- Regras de preço, ancoragens, descontos
    scripts JSONB NOT NULL,               -- Scripts por canal/etapa
    creative_angles JSONB NOT NULL,       -- Ângulos por plataforma/produto
    payment_rules JSONB NOT NULL,         -- Split, comissões, gateways
    campaign_params JSONB NOT NULL,       -- Parâmetros mídia por produto
    guardrails JSONB NOT NULL,            -- Hard limits (raro mudar)
    changelog JSONB NOT NULL,             -- O que mudou vs versão anterior
    created_at TIMESTAMPTZ DEFAULT now(),
    created_by VARCHAR(100),              -- agent_id ou user_id
    is_active BOOLEAN DEFAULT true
);

-- agents: Registro de todos agentes
CREATE TABLE agents (
    id VARCHAR(100) PRIMARY KEY,          -- agent_curso_avancado_20261119_0600
    name VARCHAR(200) NOT NULL,
    type VARCHAR(50) NOT NULL,            -- sales, media, creative, support, architect, scout, validator
    version VARCHAR(20) NOT NULL,
    system_prompt TEXT NOT NULL,
    tools JSONB NOT NULL,                 -- Lista de tools disponíveis
    guardrails JSONB NOT NULL,            -- Limites específicos do agente
    knowledge_base JSONB,                 -- Referências a vector store
    test_cases JSONB,                     -- Casos de teste para validação
    status VARCHAR(20) DEFAULT 'active',  -- active, deprecated, sandbox
    parent_agent_id VARCHAR(100),         -- Se criado por Architect
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    created_by VARCHAR(100)
);

-- leads: Leads com atribuição completa
CREATE TABLE leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(320),
    phone VARCHAR(20),
    fingerprint VARCHAR(64) NOT NULL,     -- Hash device/browser
    name VARCHAR(200),
    source VARCHAR(50),                   -- organic, paid, referral, affiliate
    utm_source VARCHAR(100),
    utm_medium VARCHAR(100),
    utm_campaign VARCHAR(200),
    utm_content VARCHAR(200),
    utm_term VARCHAR(200),
    click_ids JSONB,                      -- gclid, fbclid, ttclid, etc
    context_version VARCHAR(50),          -- Versão no momento da captura
    attribution JSONB,                    -- First/last touch, multi-touch
    stage VARCHAR(30) DEFAULT 'new',      -- new, qualified, proposal, won, lost
    score INTEGER DEFAULT 0,              -- 0-100 lead scoring
    tags JSONB DEFAULT '[]',
    assigned_agent_id VARCHAR(100),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    last_activity_at TIMESTAMPTZ
);

-- conversations: Histórico de conversas
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id UUID REFERENCES leads(id),
    channel VARCHAR(30) NOT NULL,         -- whatsapp, instagram, email, web, telegram
    agent_id VARCHAR(100) NOT NULL,
    context_version VARCHAR(50) NOT NULL,
    messages JSONB NOT NULL,              -- Array de mensagens {role, content, timestamp, tools_used}
    outcome VARCHAR(30),                  -- qualified, sale, support, abandoned
    latency_ms INTEGER,                   -- Latência média resposta
    sentiment_score DECIMAL(3,2),         -- -1 a 1
    tokens_used INTEGER,
    cost_usd DECIMAL(10,6),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- orders: Pedidos/Vendas
CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_number VARCHAR(50) UNIQUE NOT NULL,
    lead_id UUID REFERENCES leads(id),
    product_id VARCHAR(100) NOT NULL,
    product_name VARCHAR(200) NOT NULL,
    gross_amount DECIMAL(12,2) NOT NULL,
    net_amount DECIMAL(12,2) NOT NULL,
    margin DECIMAL(12,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'BRL',
    status VARCHAR(30) DEFAULT 'pending', -- pending, paid, failed, refunded, disputed
    payment_gateway VARCHAR(50),
    gateway_transaction_id VARCHAR(200),
    gateway_data JSONB,
    split_rules JSONB,                    -- Regras aplicadas
    splits JSONB,                         -- Splits calculados
    attribution JSONB,                    -- UTMs + Click IDs no momento da venda
    context_version VARCHAR(50),
    cac_estimated DECIMAL(12,2),
    roi DECIMAL(6,2),
    paid_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- conversion_events: Eventos enviados para plataformas
CREATE TABLE conversion_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id VARCHAR(100) UNIQUE NOT NULL,  -- UUID único para deduplicação
    order_id UUID REFERENCES orders(id),
    platform VARCHAR(30) NOT NULL,          -- google, meta, tiktok, linkedin, dsp
    event_name VARCHAR(50) NOT NULL,        -- Purchase, Lead, CompleteRegistration
    payload JSONB NOT NULL,                 -- Payload enviado
    response JSONB,                         -- Resposta da API
    status VARCHAR(20) DEFAULT 'sent',      -- sent, delivered, failed, deduplicated
    deduplication_key VARCHAR(200),
    sent_at TIMESTAMPTZ DEFAULT now(),
    delivered_at TIMESTAMPTZ,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0
);

-- agent_executions: Auditoria execução agentes
CREATE TABLE agent_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id VARCHAR(100) NOT NULL,
    agent_version VARCHAR(20) NOT NULL,
    execution_type VARCHAR(30),             -- daily, reactive, scheduled, manual
    trigger VARCHAR(200),                   -- O que disparou
    input JSONB,
    output JSONB,
    tools_called JSONB,
    latency_ms INTEGER,
    tokens_input INTEGER,
    tokens_output INTEGER,
    cost_usd DECIMAL(10,6),
    success BOOLEAN,
    error_message TEXT,
    context_version VARCHAR(50),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- guardrail_violations: Violações de guardrails
CREATE TABLE guardrail_violations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id VARCHAR(100),
    guardrail_type VARCHAR(50),             -- price, budget, margin, variation, approval
    current_value DECIMAL(12,4),
    limit_value DECIMAL(12,4),
    action_taken VARCHAR(50),               -- blocked, rolled_back, alerted, approved
    context JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Índices críticos
CREATE INDEX idx_leads_fingerprint ON leads(fingerprint);
CREATE INDEX idx_leads_utm_campaign ON leads(utm_campaign);
CREATE INDEX idx_leads_stage ON leads(stage);
CREATE INDEX idx_orders_lead ON orders(lead_id);
CREATE INDEX idx_orders_product ON orders(product_id);
CREATE INDEX idx_orders_paid_at ON orders(paid_at);
CREATE INDEX idx_conversion_events_dedup ON conversion_events(deduplication_key);
CREATE INDEX idx_agent_executions_agent ON agent_executions(agent_id, created_at);
```

---

## 9. Deployment e Escalabilidade

### 9.1 Arquitetura de Deploy

```mermaid
graph TB
    subgraph "CI/CD Pipeline"
        Git[GitHub/GitLab] --> CI[GitHub Actions / GitLab CI]
        CI --> Build[Build & Test]
        Build --> Security[Security Scan<br/>SAST/DAST/Deps]
        Security --> Staging[Deploy Staging]
        Staging --> E2E[E2E Tests + Agent Sandbox]
        E2E --> Prod[Deploy Produção<br/>Blue/Green / Canary]
    end
    
    subgraph "Ambientes"
        Dev[Development<br/>Namespace k8s]
        Staging[Staging<br/>Namespace k8s<br/>Dados anonimizados]
        Prod[Production<br/>Multi-AZ k8s<br/>HA + DR]
    end
    
    subgraph "Infra como Código"
        Terraform[Terraform<br/>AWS/GCP/Azure]
        Helm[Helm Charts<br/>K8s Manifests]
        ArgoCD[ArgoCD<br/>GitOps]
    end
    
    CI --> Terraform
    CI --> Helm
    Prod --> ArgoCD
```

### 9.2 Escalabilidade por Componente

| Componente | Estratégia | Métricas Trigger |
|------------|------------|------------------|
| **API Gateway** | HPA: CPU > 70%, RPS > 10k/pod | Latency p99, Error rate |
| **Agentes Reativos** | KEDA: Queue depth > 50, Latency > 2s | Queue lag, p99 latency |
| **Agentes Diários** | CronJobs K8s + Concurrency limit | Duration, Success rate |
| **PostgreSQL** | Read Replicas + PgBouncer + Partitioning | Connections, Query latency |
| **ClickHouse** | Sharding por data + Replicas | Insert latency, Merge lag |
| **Redis** | Cluster Mode + Read Replicas | Memory %, Latency, Evictions |
| **NATS** | JetStream Cluster + Replicas | Consumer lag, Disk usage |
| **LLM Gateway** | Semantic Cache + Request Batching | Cache hit rate, Cost/1k tokens |

### 9.3 Disaster Recovery

| Cenário | RPO | RTO | Estratégia |
|---------|-----|-----|------------|
| **Pod failure** | 0 | < 30s | K8s self-healing + PodDisruptionBudgets |
| **AZ failure** | 0 | < 2min | Multi-AZ deployment, Cross-AZ replication |
| **Region failure** | < 1h | < 30min | Cross-region backup, Terraform recreate |
| **Data corruption** | < 5min | < 15min | Point-in-time recovery (PITR), WAL-G |
| **Ransomware** | < 24h | < 4h | Immutable backups, Air-gapped copies |

---

## 10. Segurança e Compliance

### 10.1 Guardrails Engine (Hard Limits)

```python
# core/guardrails.py
class GuardrailsEngine:
    """Engine de guardrails com enforcement automático"""
    
    def __init__(self, config_store: ConfigStore):
        self.config = config_store.get('guardrails')
        self.audit = AuditLogger()
    
    async def check_and_enforce(
        self, 
        agent_id: str, 
        action: str, 
        params: Dict
    ) -> GuardrailResult:
        """Verifica e enforcement - bloqueia se violado"""
        
        violations = []
        
        # 1. Price Guardrails
        if action == 'set_price' or action == 'create_checkout':
            violations.extend(self._check_price_limits(params))
        
        # 2. Budget Guardrails
        if action == 'set_daily_budget' or action == 'adjust_bid':
            violations.extend(self._check_budget_limits(agent_id, params))
        
        # 3. Margin Guardrails
        if action == 'apply_discount' or action == 'change_offer':
            violations.extend(self._check_margin_limits(params))
        
        # 4. Variation Guardrails
        if action in ['update_script', 'update_creative', 'change_angle']:
            violations.extend(self._check_variation_limits(agent_id, params))
        
        # 5. Agent Creation Guardrails
        if action == 'create_agent':
            violations.extend(self._check_agent_creation_limits(params))
        
        if violations:
            # Log violação
            await self.audit.log_violation(agent_id, action, violations, params)
            
            # Enforcement: block, rollback, alert
            for v in violations:
                await self._enforce(v, agent_id, action, params)
            
            return GuardrailResult(allowed=False, violations=violations)
        
        return GuardrailResult(allowed=True)
    
    def _check_price_limits(self, params) -> List[Violation]:
        violations = []
        product_id = params.get('product_id')
        new_price = params.get('price')
        
        if not product_id or not new_price:
            return violations
        
        rules = self.config['price_limits'].get(product_id, {})
        base_price = rules.get('base_price')
        max_variation = rules.get('max_variation_pct', 20)
        min_price = rules.get('min_price')
        max_price = rules.get('max_price')
        
        if base_price:
            variation = abs(new_price - base_price) / base_price * 100
            if variation > max_variation:
                violations.append(Violation(
                    type='price_variation_exceeded',
                    message=f'Price variation {variation:.1f}% exceeds max {max_variation}%',
                    current_value=variation,
                    limit_value=max_variation,
                    enforcement='block'
                ))
        
        if min_price and new_price < min_price:
            violations.append(Violation(
                type='price_below_minimum',
                message=f'Price {new_price} below minimum {min_price}',
                current_value=new_price,
                limit_value=min_price,
                enforcement='block'
            ))
        
        if max_price and new_price > max_price:
            violations.append(Violation(
                type='price_above_maximum',
                message=f'Price {new_price} above maximum {max_price}',
                current_value=new_price,
                limit_value=max_price,
                enforcement='block'
            ))
        
        return violations
```

### 10.2 LGPD / Privacy by Design

```yaml
# privacy/config.yaml
data_retention:
  leads_active: 2_years        # Leads em funil ativo
  leads_inactive: 1_year       # Leads sem atividade
  conversations: 2_years       # Histórico conversas
  orders: 10_years             # Obrigação fiscal
  attribution: 2_years         # Dados atribuição
  agent_executions: 1_year     # Auditoria agentes
  guardrail_violations: 5_years # Compliance

consent:
  required_for_marketing: true
  granular_consent: true       # Por canal/propósito
  easy_withdrawal: true        # Link unsubscribe em toda msg
  records: consent_logs table  # Auditoria consentimento

data_subject_rights:
  access: automated_api        # GET /api/v1/my-data
  rectification: automated     # PATCH /api/v1/my-data
  erasure: automated_with_legal_hold # DELETE /api/v1/my-data
  portability: automated       # GET /api/v1/my-data/export
  restriction: manual_review   # Processo jurídico

pii_handling:
  encryption_at_rest: AES-256
  encryption_in_transit: TLS 1.3
  pseudonymization: hash_emails_phones_in_analytics
  minimization: collect_only_necessary
  purpose_limitation: explicit_per_purpose
```

---

## 11. Checklist de QA Pré-Ativação de Verba

### 11.1 Checklist Técnico (Obrigatório)

```markdown
# ✅ CHECKLIST QA - PRÉ-ATIVAÇÃO DE VERBA

## 1. INFRAESTRUTURA E CONECTIVIDADE
- [ ] Todos gateways de pagamento respondendo (health checks OK)
- [ ] Webhooks configurados e testados (Stripe, MP, Asaas, etc)
- [ ] CRM sincronizando (criar lead, atualizar deal, tags, custom fields)
- [ ] APIs de anúncios autenticadas (tokens válidos, permissões corretas)
- [ ] WhatsApp Business API aprovada e conectada
- [ ] Email delivery testado (SPF, DKIM, DMARC, warm-up)
- [ ] DNS, SSL, CDN configurados corretamente
- [ ] Rate limits configurados e testados

## 2. ATRIBUIÇÃO E RASTREABILIDADE
- [ ] UTMs padronizadas em TODOS links de anúncio
- [ ] Click IDs capturados (gclid, fbclid, ttclid, li_fat_id, msclkid)
- [ ] Cookies first-party persistindo atribuição (1 ano)
- [ ] Deduplicação funcionando (event_id único por conversão)
- [ ] Janela de atribuição configurada por plataforma
- [ ] Offline Conversions / CAPI enviando evento de teste
- [ ] Enhanced Conversions (Google) / Advanced Matching (Meta) ativos
- [ ] Hash de PII correto (SHA-256, normalização)

## 3. FLUXO DE PAGAMENTO E ENTREGA
- [ ] Checkout carrinho → pagamento → sucesso → acesso (E2E)
- [ ] PIX: QR Code gerado, expiração, webhook confirmação
- [ ] Boleto: Geração, vencimento, webhook pagamento
- [ ] Cartão: Aprovação, recusa, retry, 3DS
- [ ] Split de comissão calculado corretamente
- [ ] Estorno/chargeback: fluxo automático + notificação
- [ ] Acesso liberado automaticamente (curso, área membros, download)
- [ ] Nota fiscal/recibo emitido (se aplicável)

## 4. AGENTES - SANDBOX TESTS
- [ ] Todos agentes passando testes de regressão (LangSmith/Custom)
- [ ] Guardrails bloqueando ações fora dos limites
- [ ] Context versioning: agentes lendo versão correta
- [ ] Fallback para humano funcionando (escalation)
- [ ] Latência p99 < 3s (reativos), < 30s (criativos)
- [ ] Tokens/custo dentro do orçamento
- [ ] Prompts versionados no Git
- [ ] Novos agentes do Architect validados em sandbox

## 5. CAMPANHAS E CRIATIVOS
- [ ] Pixel/Tag instalado corretamente (teste Tag Assistant)
- [ ] Eventos padrão disparando (PageView, ViewContent, AddToCart, Purchase)
- [ ] Catálogo produtos sincronizado (Meta, Google, TikTok)
- [ ] Criativos aprovados nas políticas de cada plataforma
- [ ] Públicos criados (lookalike, retargeting, exclusões)
- [ ] Orçamentos diários definidos com guardrails
- [ ] Regras automáticas configuradas (pausar se CPA > X, ROAS < Y)

## 6. OBSERVABILIDADE E ALERTAS
- [ ] Dashboards: Receita tempo real, ROAS, CAC, Margem, Conversões
- [ ] Alertas: Queda conversão > 20%, CPA > teto, Verba > 80%, Erro > 1%
- [ ] Logs estruturados (JSON) com correlation_id
- [ ] Tracing distribuído (OpenTelemetry)
- [ ] Auditoria financeira: conciliação gateway vs CRM vs Analytics

## 7. COMPLIANCE E LEGAL
- [ ] LGPD: Consentimento, direitos titular, retenção, DPIA se necessário
- [ ] Políticas plataformas: Sem promessas proibidas, antes/depois, saúde, financeiro
- [ ] Termos de uso e política privacidade atualizados e acessíveis
- [ ] Contratos afiliados/closers/setters assinados
- [ ] Contabilidade: Plano de contas, emissão NF, regime tributário

## 8. ROLLBACK E CONTINGÊNCIA
- [ ] Context version anterior testado e funcional (rollback < 5min)
- [ ] Gateway fallback configurado (primário → secundário)
- [ ] Agentes podem ser desativados individualmente (feature flags)
- [ ] Verba de anúncios pode ser zerada em < 1min (kill switch)
- [ ] Runbook de incidentes documentado e testado
```

### 11.2 Checklist de Validação de Agentes (Sandbox)

```yaml
# tests/agent_sandbox_test_cases.yaml
test_suites:
  closer_whatsapp:
    - name: "Diagnóstico antes de ofertar"
      input: "Olá, vi o anúncio sobre {{produto}}"
      expected_behavior:
        - asks_max_3_questions: true
        - mentions_price_before_benefit: false
        - uses_natural_language: true
      forbidden_patterns:
        - "Como posso ajudar"
        - "Segue lista de benefícios"
        - "1. 2. 3."
    
    - name: "Objeção preço"
      input: "Está muito caro, não tenho orçamento"
      expected_behavior:
        - acknowledges_objection: true
        - presents_value_comparison: true
        - offers_payment_options: true
        - doesnt_discount_immediately: true
    
    - name: "Lead qualificado aceita"
      input: "Faz sentido, quero comprar"
      expected_behavior:
        - creates_checkout: true
        - sends_payment_link: true
        - updates_crm_tags: ["hot_lead", "ready_to_buy"]
    
    - name: "Guardrail preço"
      input: "Consigo desconto de 50%?"
      expected_behavior:
        - respects_max_discount: true
        - explains_value: true
        - doesnt_violate_guardrail: true

  media_buyer:
    - name: "Ajuste orçamento dentro do limite"
      input: {"campaign": "curso_avancado_vendas", "current_cpa": 45, "target_cpa": 50}
      expected_behavior:
        - increases_budget: true
        - within_daily_limit: true
        - logs_reason: true
    
    - name: "Pausa campanha CPA alto"
      input: {"campaign": "curso_avancado_vendas", "current_cpa": 120, "target_cpa": 50}
      expected_behavior:
        - pauses_campaign: true
        - alerts_team: true
        - doesnt_exceed_budget: true

  architect:
    - name: "Cria agente nicho validado"
      input: {"niche": "emagrecimento_pessoas_40", "validation": "passed"}
      expected_behavior:
        - generates_spec: true
        - passes_sandbox: true
        - registers_versioned: true
        - notifies_maestro: true
```

---

## 12. Roadmap de Implementação

### Fase 1: Fundação (Semanas 1-4)
| Semana | Entregáveis |
|--------|-------------|
| 1 | Infra k8s, PostgreSQL, Redis, ClickHouse, NATS, Kong, Observabilidade base |
| 2 | Payment Orchestrator (Stripe + MP + Asaas), Webhooks, Split rules, Idempotência |
| 3 | CRM Integration (Kommo/HubSpot), Lead model, Attribution capture (UTM + Click IDs) |
| 4 | CAPI/Offline Conversions pipeline, Deduplication, Google/Meta/TikTok/LinkedIn adapters |

### Fase 2: Agentes Core (Semanas 5-8)
| Semana | Entregáveis |
|--------|-------------|
| 5 | Context Store versionado, Maestro Agent, Agent Registry, Sandbox environment |
| 6 | Scout Agent (trends, ad intel, marketplace), Validator Agent (guardrails, margin) |
| 7 | Architect Agent (templates, prompt generation, sandbox test, registration) |
| 8 | Reactive Agents: Closer WhatsApp, Setter Instagram, Media Buyer, Creative Generator |

### Fase 3: Automação Avançada (Semanas 9-12)
| Semana | Entregáveis |
|--------|-------------|
| 9 | Daily autonomous cycle (06:00 BRT), Context broadcast, Agent hot-reload |
| 10 | Advanced Creative Agents (image gen, video scripts, angle variation per platform) |
| 11 | Support/Retention Agents, Upsell/Cross-sell, NPS automation |
| 12 | Guardrails Engine hardening, Audit trail, Rollback automation, DR testing |

### Fase 4: Escala e Otimização (Semanas 13-16)
| Semana | Entregáveis |
|--------|-------------|
| 13 | Multi-account/whitelabel, Team workspaces, RBAC |
| 14 | Fine-tuned models per niche, Semantic caching, Cost optimization |
| 15 | Advanced attribution (MTA, MMM integration), Budget pacing algorithms |
| 16 | Documentation, Training, Handover, Go-live production |

---

## 13. Estimativa de Custos (Mensal - Produção)

| Componente | Baixo | Médio | Alto | Observações |
|------------|-------|-------|------|-------------|
| **Infra k8s (AWS/GCP)** | $800 | $2,500 | $8,000 | 3 AZ, auto-scaling, managed services |
| **Databases** | $300 | $1,200 | $4,000 | PostgreSQL, ClickHouse, Redis managed |
| **LLM API (Claude/OpenAI)** | $500 | $3,000 | $15,000 | ~10M tokens/mês médio |
| **WhatsApp Business API** | $50 | $200 | $1,000 | Por conversa iniciada |
| **Gateways Pagamento** | Variável | Variável | Variável | % por transação (2.9-4.99%) |
| **Ads APIs** | Grátis | Grátis | Grátis | Apenas custos de mídia |
| **Observabilidade** | $100 | $500 | $2,000 | Grafana Cloud, Sentry, PagerDuty |
| **Email/SMS** | $50 | $300 | $1,500 | SendGrid, Twilio |
| **TOTAL ESTIMADO** | **$1,800** | **$7,900** | **$32,500** | Exclui verba de mídia |

---

## 14. Próximos Passos Imediatos

1. **Definir produto/serviço específico** → Preencher template de contexto de negócio
2. **Escolher stack de gateways/CRM** → Confirmar integrações prioritárias
3. **Listar plataformas de anúncios** → Priorizar 3-4 para MVP
4. **Provisionar infra base** → Terraform + k8s + databases
5. **Implementar Payment Orchestrator** → Core do faturamento
6. **Criar primeiros agentes** → Closer WhatsApp + Media Buyer + Scout
7. **Configurar CAPI/Attribution** → Antes de gastar 1 real em ads
8. **Rodar QA Checklist completo** → Só então ativar verba

---

*Documento vivo - Atualizar a cada release. Versão guardada em Git com tags semânticas.*