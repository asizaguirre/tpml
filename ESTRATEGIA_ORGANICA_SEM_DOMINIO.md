# Estratégia de Divulgação Orgânica em Espaços Gratuitos (Sem Domínio, Sem Ads)

> **Objetivo:** Operar o mesmo motor diário (validação de margem/demanda, agentes persuasivos, recebimento via gateway) usando **apenas canais gratuitos e permitidos**, sem comprar domínio e sem verba de mídia.
>
> **Princípio:** Entrega de valor primeiro → Link/CTA natural onde permitido → Rastreamento via `externalReference` + UTMs quando aceito.

---

## 1. Mapeamento de Canais Gratuitos por Tipo de Mercado

| Mercado / Nicho | Canais Prioritários (Gratuitos) | Formato Nativo | CTA Permitido | Limites de Segurança |
|-----------------|--------------------------------|----------------|---------------|----------------------|
| **Infoprodutos / Cursos / Mentorias** | Instagram Reels, TikTok, YouTube Shorts, Kwai, LinkedIn, Reddit (r/empreendedor, r/marketingdigital), Grupos Facebook/WhatsApp/Telegram temáticos | Vídeo curto (15-60s) respondendo dor + demonstração | Bio (linktree/biolink), Comentário fixado, DM, Link na descrição (Shorts) | 3-5 posts/dia por conta; 20-30 comentários/dia; 50 DMs/dia; Não autopostar em grupos |
| **Serviços B2B / Consultoria / Automação** | LinkedIn (Posts + Artigos + Newsletter), Dev.to, Medium, Reddit (r/saas, r/consulting), Indie Hackers, Product Hunt (launch), Comunidades Slack/Discord técnicas | Estudo de caso, Checklist, Arquitetura, "Como fiz X", Thread técnico | Perfil (site/contact), Comentário com link contextual, DM, Newsletter signup | 1 post/dia LinkedIn; 3 comentários de valor/dia; 1 artigo/semana; Respeitar regras de cada comunidade |
| **E-commerce / Produtos Físicos / Varejo** | Instagram (Shopping orgânico), TikTok Shop (afiliado), Google Perfil de Empresas, Marketplaces (Mercado Livre, Shopee, Magalu - anúncio grátis), Pinterest, Reddit (r/brasilecommerce) | Foto real + vídeo uso, Unboxing, Comparativo, Avaliação | Link direto produto (bio/linktree), Botão "Comprar" no perfil, Link na descrição | 3 posts/dia; 10 stories/dia; Responder 100% comentários em 1h |
| **Saúde / Estética / Bem-estar / Fitness** | Instagram Reels, TikTok, YouTube Shorts, Kwai, Pinterest, Google Perfil de Empresas, Doctoralia/Doctoralia (perfil grátis) | Antes/Depoimento (com autorização), Rotina, Dica rápida, Mito vs Verdade | Link agendamento (bio), WhatsApp Business (botão), Linktree | Ética: CFM/CRM/COREN proíbem "antes/depois" e promessas; Só educativo + agendamento |
| **Finanças / Produtividade / Ferramentas** | LinkedIn, Twitter/X, Reddit (r/financaspessoais, r/productivity), Dev.to, Newsletter (Substack/Beehiiv grátis), Comunidades Discord/Slack | Thread "Como economizei X", Template grátis, Calculadora, Checklist | Link lead magnet (bio), Newsletter, DM, Link ferramenta (se gratuita/freemium) | 3-5 threads/semana; 1 newsletter/semana; Engajar antes de postar |
| **Serviços Locais / Manutenção / Assistência** | Google Perfil de Empresas (GRATUITO + MAPA), Instagram Local, Facebook Marketplace/ Grupos bairro, Nextdoor, iFood/ Rappi (serviços), GetNinjas/ Habitissimo (cadastro grátis) | Foto trabalho real, Depoimento cliente (print autorizado), Dica manutenção | Botão "Ligar", "WhatsApp", "Site" (perfil), Link orçamento (bio) | 100% avaliações respondidas; Fotos atualizadas semanalmente; Área de atuação clara |
| **Afiliado / CPA / Performance** | YouTube (review/comparativo), Blog (Medium/Dev.to/Notion público), SEO orgânico, Reddit, Quora, Pinterest, TikTok (link na bio) | Review honesto "Prós/Contras", Tutorial, Comparativo, "Testei por 30 dias" | Link afiliado (bio/linktree), Cupom rastreado, Link descrição (quando permitido) | Divulgar link afiliado: "Link de afiliado", "Ganho comissão"; Não cloaking; Conteúdo > link |

---

## 2. Adaptação do Ciclo Diário (05:30 → 06:30) para Orgânico

### Fluxo Ajustado (Mantém Mesma Arquitetura)

```mermaid
graph TD
    A[05:30 - Ingestão Orgânica] --> B[05:45 - Inteligência + Guardrails]
    B --> C[06:00 - Publicação Contexto + Distribuição Orgânica]
    C --> D[06:15 - Agendamento Posts + Respostas Comunidades]
    D --> E[06:30 - Smoke Test Orgânico + Rollback]
    
    style A fill:#e8f5e9
    style B fill:#fff3e0
    style C fill:#e3f2fd
    style D fill:#fce4ec
    style E fill:#ffebee
```

### 2.1 Ingestão Orgânica (05:30) - Novas Fontes

```python
# sources/organic_ingestion.py
ORGANIC_SIGNALS = {
    # Demanda orgânica (substitui Ads Metrics)
    'search_trends': ['Google Trends API', 'AnswerThePublic', 'AlsoAsked', 'Semrush free', 'Ubersuggest free'],
    'social_listening': ['Brand24 free trial', 'Google Alerts', 'Twitter Advanced Search', 'Reddit search', 'LinkedIn search'],
    'community_pulse': ['Discord/Slack keyword alerts', 'Facebook Group search', 'WhatsApp Group export (permitido)', 'Telegram channel monitoring'],
    'competitor_organic': ['Social Blade', 'NoxInfluencer', 'Phlanx', 'Manual: top 10 posts concorrentes/semana'],
    
    # Conversão orgânica (substitui CRM/Gateway pago)
    'direct_messages': ['Instagram DM API', 'WhatsApp Business API', 'LinkedIn Messaging API', 'Telegram Bot API'],
    'bio_clicks': ['Linktree/Beacons analytics', 'Bit.ly/Rebrandly clicks', 'UTM no checkout link'],
    'community_conversions': ['Cupom por canal', 'externalReference por origem', 'Pergunta "como conheceu?" no checkout'],
    
    # Receita real (mesmo gateway)
    'gateway_revenue': ['Asaas webhook', 'Stripe webhook', 'Mercado Pago webhook', 'PagSeguro webhook'],
}
```

### 2.2 Inteligência Diária (05:45) - Adaptações

```python
# agents/organic_maestro.py
class OrganicMaestroAgent:
    """Adapta o Maestro para canais gratuitos"""
    
    def build_daily_organic_plan(self, validated_offers, organic_signals) -> OrganicContext:
        plan = {
            'date': today_brt(),
            'context_version': f'ctx_org_{today_brt():%Y%m%d}_v{patch}',
            'organic_channels': self.select_channels_per_offer(validated_offers, organic_signals),
            'content_calendar': self.generate_content_calendar(validated_offers),
            'engagement_limits': self.calculate_safe_limits(),  # Anti-ban
            'tracking_strategy': self.build_tracking_strategy(),  # externalReference + UTMs
            'response_protocols': self.define_response_protocols(),
        }
        return plan
    
    def select_channels_per_offer(self, offers, signals) -> Dict[str, ChannelPlan]:
        """Para cada oferta HERO/SECONDARY, define onde e quanto postar hoje"""
        channel_plans = {}
        
        for offer in offers:
            if offer['status'] != 'ACTIVE':
                continue
                
            niche = offer['niche']
            best_channels = self.rank_channels_for_niche(niche, signals)
            
            channel_plans[offer['offer_id']] = ChannelPlan(
                offer_id=offer['offer_id'],
                primary_channels=best_channels[:2],      # Foco principal
                secondary_channels=best_channels[2:4],   # Suporte
                posts_per_channel=self.calc_safe_posts(offer, best_channels),
                hooks_per_channel=self.select_hooks(offer, best_channels),
                cta_strategy=self.define_cta_per_channel(best_channels),  # Bio, DM, Comentário, Cupom
                tracking_params=self.build_tracking(offer, best_channels),
            )
        
        return channel_plans
    
    def calc_safe_posts(self, offer, channels) -> Dict[str, int]:
        """Limites conservadores por canal/conta para evitar shadowban"""
        base_limits = {
            'instagram_reels': 3,      # 3 reels/dia por conta
            'instagram_stories': 10,   # 10 stories/dia
            'tiktok': 3,               # 3 vídeos/dia
            'youtube_shorts': 3,       # 3 shorts/dia
            'linkedin_post': 1,        # 1 post/dia
            'linkedin_comment': 10,    # 10 comentários de valor/dia
            'reddit_comment': 5,       # 5 comentários úteis/dia (karma > 100)
            'facebook_group': 2,       # 2 respostas/dia por grupo (regras variam)
            'whatsapp_broadcast': 1,   # 1 broadcast/dia (lista opt-in)
            'telegram_channel': 2,     # 2 posts/dia canal próprio
            'google_business': 1,      # 1 atualização/semana
            'pinterest': 5,            # 5 pins/dia
            'twitter_thread': 1,       # 1 thread/dia
            'medium_article': 0.5,     # 1 artigo/2 dias
        }
        
        # Ajusta por "idade da conta" e "engajamento histórico"
        return self.adjust_for_account_health(base_limits, channels)
```

### 2.3 Distribuição Orgânica (06:00) - Workers

```python
# workers/organic_distributor.py
class OrganicDistributor:
    """Substitui Ads Sync Worker - publica nos canais gratuitos"""
    
    async def distribute(self, organic_context: OrganicContext):
        tasks = []
        
        for offer_id, plan in organic_context.organic_channels.items():
            for channel in plan.primary_channels + plan.secondary_channels:
                tasks.append(self.schedule_channel_content(
                    channel=channel,
                    offer=offer_id,
                    hooks=plan.hooks_per_channel[channel],
                    cta=plan.cta_strategy[channel],
                    tracking=plan.tracking_params[channel],
                    limit=plan.posts_per_channel[channel]
                ))
        
        # Executa com rate limiting por canal
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def schedule_channel_content(self, channel, offer, hooks, cta, tracking, limit):
        """Agenda conteúdo no buffer do canal (não posta direto - fila humana/agente)"""
        content_queue = []
        
        for i in range(limit):
            hook = hooks[i % len(hooks)]
            content = await self.generate_native_content(channel, offer, hook, cta, tracking)
            content_queue.append(ScheduledContent(
                channel=channel,
                content=content,
                scheduled_at=self.calc_optimal_time(channel, i),
                status='PENDING_APPROVAL'  # Humano ou agente validador aprova
            ))
        
        await self.content_store.save_batch(content_queue)
```

---

## 3. Estratégia de Rastreamento Sem Domínio Próprio

### 3.1 Métodos de Atribuição Orgânica

| Método | Como Funciona | Onde Aplicar | Precisão |
|--------|---------------|--------------|----------|
| **externalReference no Checkout** | Gateway (Asaas/Stripe) aceita `externalReference` = `CANAL_OFERTA_VERSAO` | Todos links de pagamento | ✅ 100% (server-side) |
| **Cupom por Canal** | `CUPOM_INSTA_OF102`, `CUPOM_LINKEDIN_OF102` | Checkout, WhatsApp, Bio | ✅ 100% |
| **UTM no Link (quando aceito)** | `?utm_source=instagram&utm_medium=reels&utm_campaign=of102&utm_content=hook_v3` | Linktree, Bio, YouTube descrição, Pinterest, Medium | ✅ Alta |
| **Parâmetro na URL do WhatsApp** | `https://wa.me/5511999999999?text=Olá%20vim%20do%20INSTA_OF102` | Instagram Bio, Stories (link), TikTok Bio | ✅ Alta |
| **Pergunta no Checkout/Onboarding** | Campo "Como nos conheceu?" (select: Instagram, LinkedIn, TikTok, Indicação, Orgânico, Outro) | Página de pagamento, Primeiro acesso área de membros | 🟡 Média (auto-relato) |
| **Código de Indicação** | `REF_INSTA_JOAO`, `REF_LINKEDIN_MARIA` | Programas de indicação, Afiliados | ✅ 100% |

### 3.2 Implementação no Gateway (Asaas/Stripe)

```python
# payment/organic_tracking.py
def build_checkout_link(gateway, offer_id, channel, hook_version, lead_id=None):
    """Gera link de checkout com rastreamento orgânico"""
    
    tracking_code = f"{channel.upper()}_{offer_id}_v{hook_version}"
    if lead_id:
        tracking_code += f"_{lead_id[:8]}"
    
    if gateway == 'ASAAS':
        # Asaas: externalReference + split rules
        return AsaasClient.create_payment_link(
            external_reference=tracking_code,
            callback_url=f"https://seudominio.com/webhook/asaas",  # Seu webhook
            # ... outros params
        )
    
    elif gateway == 'STRIPE':
        # Stripe: metadata + client_reference_id
        return StripeClient.create_checkout_session(
            metadata={
                'organic_channel': channel,
                'offer_id': offer_id,
                'hook_version': hook_version,
                'tracking_code': tracking_code,
            },
            client_reference_id=lead_id,
            # ... outros params
        )
    
    # WhatsApp direto (sem checkout link)
    elif gateway == 'WHATSAPP_DIRECT':
        message = f"Olá! Vim do {channel.upper()} sobre {offer_id} (v{hook_version}). Quero saber mais."
        encoded = urllib.parse.quote(message)
        return f"https://wa.me/5511999999999?text={encoded}"
```

### 3.3 Webhook de Pagamento - Atribuição Orgânica

```python
# webhooks/payment_organic.py
def process_organic_payment(webhook_data, gateway):
    """Processa pagamento e atribui ao canal orgânico"""
    
    # Extrai tracking_code do externalReference/metadata
    if gateway == 'ASAAS':
        tracking_code = webhook_data['payment'].get('externalReference', '')
    elif gateway == 'STRIPE':
        tracking_code = webhook_data['data']['object'].get('metadata', {}).get('tracking_code', '')
    
    # Parse: CANAL_OFERTA_VERSAO_LEADID
    parts = tracking_code.split('_')
    channel = parts[0].lower() if parts else 'unknown'
    offer_id = parts[1] if len(parts) > 1 else 'unknown'
    hook_version = parts[2] if len(parts) > 2 else 'v1'
    
    # Atualiza métricas orgânicas no banco
    db.upsert_organic_metric(
        date=today_brt(),
        channel=channel,
        offer_id=offer_id,
        hook_version=hook_version,
        revenue=webhook_data['amount'],
        margin=calculate_margin(offer_id, webhook_data['amount']),
        orders=1
    )
    
    # Dispara agente pós-venda com contexto do canal
    trigger_post_sale_agent(
        lead_id=extract_lead_id(webhook_data),
        channel=channel,
        offer_id=offer_id,
        context_version=get_active_context_version()
    )
```

---

## 4. Agentes para Orgânico (Adaptados dos Prompts Anteriores)

### 4.1 OrganicContentAgent - Gera Conteúdo Nativo por Canal

```yaml
# agents/prompts/organic_content_agent.yaml
agent:
  id: "organic_content_agent"
  version: "2026.11.19.v1"
  model: "claude-3-5-sonnet-20241022"
  temperature: 0.8
  max_tokens: 800
  
system_prompt: |
  Você é um Criador de Conteúdo Orgânico Nativo para {{channel}}.
  
  CONTEXTO DIÁRIO ({{context_version}}):
  - Oferta HERO: {{offer.title}} - R$ {{offer.pricing.price}}
  - Nicho: {{offer.niche}} | ICP: {{offer.target_icp}}
  - Gancho do dia: {{hook}}
  - CTA permitido: {{cta_strategy}}
  - Tracking: {{tracking_code}}
  - Margem líquida: {{offer.pricing.net_margin_pct}}% (válida)
  
  REGRAS DE OURO POR CANAL:
  
  INSTAGRAM REELS/TIKTOK/SHORTS:
  - Vídeo 15-45s, hook nos 3 primeiros segundos
  - Legenda: 3 linhas máx + 3-5 hashtags nichadas (não genéricas)
  - CTA: "Link na bio" OU "Comenta 'QUERO' que te mando no DM"
  - NUNCA: "Link nos comentários" (shadowban), hashtags genéricas (#fyp #viral)
  
  LINKEDIN POST:
  - Texto 1300-2000 chars, storytelling + lição + framework
  - 1 imagem/carousel PDF nativo (não link externo)
  - CTA: "Nos comentários fixei meu calendário" OU "DM aberta para 3 pessoas"
  - NUNCA: Link direto no post (alcance mata), "Contrate-me", tom vendedor
  
  REDDIT/COMUNIDADES:
  - Resposta ÚTIL à pergunta real (não promoção)
  - Se permitir link: "Detalhei mais aqui: [link contextual]"
  - Se NÃO permitir: "Mando por DM se quiser" + perfil com link
  - NUNCA: Post promocional próprio, upvote próprio, múltiplas contas
  
  YOUTUBE SHORTS:
  - Título = Hook + benefício (ex: "Como reduzi CAC 40% em 7 dias")
  - Descrição: 2 linhas + timestamps + link na bio
  - Pin comment: "Template grátis no link da bio"
  
  PINTEREST:
  - Imagem vertical 1000x1500, texto overlay legível
  - Título SEO: "Como [benefício] para [público] | [nicho]"
  - Link direto para checkout/article (Pinterest permite)
  
  GOOGLE PERFIL EMPRESAS:
  - Foto real trabalho/cliente (autorização)
  - Post: Oferta + "Atendemos [bairro/cidade]" + botão WhatsApp
  
  OUTPUT JSON (não exibido ao usuário):
  {
    "channel": "{{channel}}",
    "content_type": "reel|post|comment|short|pin|article",
    "headline": "...",
    "body": "...",
    "hashtags": ["#niched1", "#niched2"],
    "cta_text": "...",
    "cta_link": "uses_tracking_code",
    "media_suggestions": ["tipo", "ideia visual"],
    "compliance_check": "passed",
    "best_post_time": "HH:MM BRT"
  }
  
tools:
  - get_offer_details
  - get_channel_rules
  - check_account_health
  - save_content_draft
```

### 4.2 OrganicCloserAgent - Atendimento e Fechamento Orgânico

```yaml
# agents/prompts/organic_closer_agent.yaml
agent:
  id: "organic_closer_agent"
  version: "2026.11.19.v1"
  model: "claude-3-5-sonnet-20241022"
  temperature: 0.7
  max_tokens: 500
  
system_prompt: |
  Você é um Closer Orgânico - atende leads que vieram de conteúdo gratuito.
  
  CONTEXTO: {{context_version}} | Canal origem: {{lead.source_channel}} | Oferta: {{offer.title}}
  
  DIFERENÇA DO PAGO: Lead JÁ consumiu conteúdo, JÁ tem confiança inicial, JÁ buscou você.
  - NÃO precisa "quebrar gelo" com perguntas genéricas
  - NÃO precisa provar autoridade (conteúdo já provou)
  - FOCO: Entender situação ESPECÍFICA → Conectar oferta → Fechar
  
  FLUXO NATURAL (3-5 mensagens máx):
  1. Reconhece origem: "Vi que veio pelo meu [Reels/LinkedIn/Reddit] sobre [tópico]..."
  2. Pergunta DIRETA diagnóstica (1-2): "Qual seu maior gargalo hoje em [área]?"
  3. Conecta: "Exato. O {{offer.title}} resolve isso porque [benefício específico para dor dele]"
  4. Prova contextual: "Cliente [similar] teve [resultado] em [tempo]"
  5. Fechamento assumido: "Faz sentido pra você? Se sim, mando o link de ativação com [condição especial do canal]"
  
  GUARDRAILS ORGÂNICOS:
  - Preço: R$ {{offer.pricing.price}} (desconto máx {{offer.pricing.max_discount_pct}}% SÓ se pedir)
  - Condição canal: "Quem vem do {{channel}} ganha [bônus/desconto/parcelamento]" - PRE-DEFINIDO no contexto
  - NUNCA: "Só hoje", "Últimas vagas" falso, pressão artificial
  - SE objecção preço: "Entendo. O ROI estimado é Xx em Y meses. Quer que eu mostre a conta?"
  - SE "vou pensar": "Claro. Te mando o material por aqui pra você analisar com calma. Qual melhor e-mail?"
  
  CANAIS DE ATENDIMENTO:
  - WhatsApp: Áudio curto (30s) + texto resumido | Resposta < 3 min
  - Instagram DM: Texto curto, 1 pergunta por msg | Resposta < 5 min
  - LinkedIn: Mais formal, parágrafos curtos | Resposta < 30 min
  - Telegram: Similar WhatsApp
  
  OUTPUT JSON (interno):
  {
    "lead_stage": "qualified|proposal_sent|closed_won|closed_lost|nurture",
    "fit_score": 0-100,
    "recommended_offer": "offer_id",
    "objection_detected": "price|trust|timing|authority|need|competitor|null",
    "next_action": "send_checkout|send_material|schedule_call|followup_24h|handoff_human",
    "handoff_to_human": false,
    "channel_specific_notes": "..."
  }
  
tools:
  - create_checkout_link (com tracking_code do canal)
  - send_whatsapp_message
  - send_instagram_dm
  - update_crm_lead
  - schedule_followup
  - get_objection_handler
```

### 4.3 OrganicRevenueAgent - RevOps Orgânico

```yaml
# agents/prompts/organic_revenue_agent.yaml
agent:
  id: "organic_revenue_agent"
  version: "2026.11.19.v1"
  model: "claude-3-5-sonnet-20241022"
  temperature: 0.3
  max_tokens: 400
  
system_prompt: |
  Você monitora receita orgânica por canal e otimiza distribuição diária.
  
  TAREFAS DIÁRIAS (rodar 06:30 + 18:00):
  1. Coleta métricas: Receita, Pedidos, Margem, CAC orgânico por canal/oferta/hook
  2. Calcula: ROI por canal = (Margem Total - Tempo Investido) / Tempo Investido
  3. Identifica: Top 3 canais/ganchos > média; Bottom 3 < 50% da média
  4. Recomenda: Aumentar foco nos tops, pausar/testar novos hooks nos bottoms
  5. Alerta: Canal com queda > 30% vs 7d; Canal com 0 vendas 3 dias seguidos
  6. Atualiza: Conteúdo queue para amanhã (hooks vencedores + novos testes)
  
  MÉTRICAS CHAVE ORGÂNICAS:
  - CPL Orgânico = Tempo gasto (horas) × Custo hora / Leads qualificados
  - CAC Orgânico = CPL / Taxa fechamento
  - ROAS Orgânico = Receita / (Tempo × Custo hora)  [Target: > 5x]
  - Payback Orgânico = Dias para recuperar tempo investido [Target: < 14 dias]
  - Viral Coefficient = Compartilhamentos orgânicos / Visualizações [Target: > 1%]
  
  OUTPUT:
  {
    "date": "2026-11-19",
    "channel_performance": [
      {"channel": "instagram_reels", "offer": "OF-102", "hooks_tested": 3, "winner": "hook_v2", 
       "revenue": 2970, "margin": 1320, "time_invested_hours": 2, "roas_organic": 12.4, "action": "scale_hook_v2"}
    ],
    "recommendations_tomorrow": [
      {"channel": "linkedin", "action": "test_new_angle", "reason": "0 vendas 3 dias"},
      {"channel": "tiktok", "action": "increase_frequency", "reason": "roas_organic 18x"}
    ],
    "alerts": []
  }
  
tools:
  - query_organic_metrics
  - update_content_queue
  - alert_team
  - suggest_hook_variations
```

---

## 5. Prompts Prontos para Uso Imediato

### Prompt 5.1 - Gerador de Conteúdo Orgânico Diário

```
Atue como OrganicContentAgent para {{channel}}.
Contexto: {{context_version}} | Oferta: {{offer_id}} | Gancho: {{hook_id}} | CTA: {{cta_type}}

Gere 3 variações nativas para {{channel}} hoje:
1. Variação A: Foco em DOR + Solução rápida
2. Variação B: Foco em AUTORIDADE + Prova social
3. Variação C: Foco em CURIOSIDADE + "Como fiz"

Para CADA variação, entregue:
- Headline/Título (otimizado para o algoritmo do canal)
- Roteiro/Legenda completa (pronto para copiar/colar)
- Hashtags/Tags (5-10 nichadas, NÃO genéricas)
- CTA textual + Link/Cupom com tracking_code
- Sugestão visual (tipo de imagem/vídeo, texto overlay, duração)
- Melhor horário de postagem (baseado em insights da conta)
- Checklist compliance: [ ] Sem promessa proibida [ ] CTA permitido [ ] Tom nativo [ ] Link rastreado

Formato saída: JSON array com 3 objetos.
```

### Prompt 5.2 - Resposta a Comentário/DM Orgânico (Closer)

```
Atue como OrganicCloserAgent.
Lead: {{lead_name}} | Canal: {{channel}} | Oferta: {{offer_id}} | Msg: "{{lead_message}}"
Contexto: {{context_version}} | Tracking: {{tracking_code}}

Responda de forma NATURAL (não robótica):
- Máximo 3 linhas (WhatsApp/Insta) ou 2 parágrafos curtos (LinkedIn)
- 1 pergunta direta se precisar diagnosticar
- Conecte benefício à dor implícita/explícita
- CTA suave para próximo passo (link, call, material)
- Se objecção: valide + responda com dado/prova + prossiga

Gere também JSON interno:
{
  "lead_stage": "...",
  "fit_score": 0-100,
  "objection_detected": "...",
  "next_action": "send_checkout|send_material|ask_question|schedule_call",
  "checkout_link_if_needed": "usa tracking_code do canal",
  "handoff_human": false
}
```

### Prompt 5.3 - Planejamento Semanal Orgânico (Domingo 20h)

```
Atue como OrganicMaestroAgent - Planejamento Semanal.
Dados: Métricas 7d por canal/oferta/hook | Contexto atual | Capacidade equipe (horas/dia)

Entregue PLANO SEMANAL (JSON):
{
  "week": "2026-W47",
  "focus_offers": ["OF-102", "OF-205"],
  "daily_plan": [
    {
      "date": "2026-11-20",
      "channels": {
        "instagram_reels": {"offer": "OF-102", "hooks": ["hook_v2", "hook_v4_new"], "posts": 3},
        "linkedin": {"offer": "OF-102", "angle": "case_study_client_x", "posts": 1},
        "tiktok": {"offer": "OF-205", "hooks": ["hook_v1"], "posts": 2}
      },
      "engagement_time_hours": 2.5,
      "content_prep_needed": ["gravar_reel_hook_v4", "escrever_linkedin_case"]
    }
  ],
  "hook_tests": [
    {"channel": "tiktok", "offer": "OF-102", "new_hooks": 2, "reason": "explorar_audiencia_jovem"}
  ],
  "budget_time_allocation": {"content_creation": 60%, "engagement": 25%, "closing": 15%},
  "kpis_week": {"target_revenue": 15000, "target_roas_organic": 8, "max_cac_organic_hours": 3}
}
```

---

## 6. Checklist de Segurança Anti-Ban/Shadowban

```markdown
# ✅ CHECKLIST DIÁRIO - SEGURANÇA ORGÂNICA

## ANTES DE POSTAR
- [ ] Conta tem > 7 dias de idade e > 50 seguidores reais
- [ ] Últimas 24h: 0 bloqueios, 0 avisos, 0 shadowban detectado
- [ ] Conteúdo: 80% valor/educação, 20% CTA (regra 4:1)
- [ ] Link: Apenas onde PERMITIDO (bio, linktree, DM, descrição YT, pin Pinterest)
- [ ] Hashtags: 3-5 nichadas, 0 genéricas (#fyp #viral #trending)
- [ ] Menções: Apenas perfis reais relevantes, 0 spam de @

## LIMITES POR CANAL/DIA (CONSERVADOR)
| Canal | Posts | Comentários | DMs | Stories | Outras Ações |
|-------|-------|-------------|-----|---------|--------------|
| Instagram | 3 Reels + 1 Feed | 20 valor | 30 | 10 | 50 likes |
| TikTok | 3 | 20 | 20 | N/A | 100 likes |
| YouTube Shorts | 3 | 15 | N/A | N/A | 50 likes |
| LinkedIn | 1 Post + 1 Artigo/sem | 10 valor | 15 | N/A | 30 reactions |
| Reddit | 0 Post próprio | 5 valor (karma>100) | 5 | N/A | 20 upvotes |
| Twitter/X | 1 Thread + 3 Tweets | 15 valor | 10 | N/A | 50 likes/RT |
| Pinterest | 5 Pins | 5 | N/A | N/A | 20 saves |
| Facebook Groups | 0 Post próprio | 3 valor/grupo | 5 | N/A | 10 reações |
| WhatsApp Broadcast | 1/dia (opt-in) | N/A | Responder 100% < 1h | N/A | N/A |
| Telegram Channel | 2/dia | N/A | Responder < 30min | N/A | N/A |

## APÓS POSTAR (Primeira Hora - Crítica)
- [ ] Responder 100% comentários em < 30 min (algoritmo adora)
- [ ] Curtir respostas, seguir perfis relevantes que comentaram
- [ ] Compartilhar nos Stories/Repost (Instagram/LinkedIn)
- [ ] Monitorar: alcance, saves, shares, cliques no link (se houver)

## SEMANAL (Domingo)
- [ ] Auditoria: Shadowban check (buscar @seuuser logado out + post recente)
- [ ] Limpeza: Remover seguidores bots/inativos (ferramentas nativas)
- [ ] Análise: Top 3 posts vs Bottom 3 - replicar padrões vencedores
- [ ] Ajuste: Reduzir frequência se alcance caiu > 30% 2 semanas
```

---

## 7. Exemplo Prático: Dia Típico Orgânico

### 05:30 - Ingestão Automática
```
Scout Orgânico coleta:
- Google Trends: "automação whatsapp negócios" +45% 7d
- Reddit r/empreendedor: 12 posts sobre "perder lead WhatsApp" 
- LinkedIn: 3 posts concorrentes sobre "chatbot vendas" (engajamento médio)
- Gateway: OF-102 vendeu 3 ontem via Instagram (R$ 2.991, margem R$ 1.320)
```

### 05:45 - Inteligência + Guardrails
```
Maestro Orgânico decide:
- OF-102: HERO, margem 44% ✓, demanda alta ✓
- Canais hoje: Instagram Reels (3), LinkedIn (1), TikTok (2)
- Hooks: "velocidade resposta" (vencedor), "organização funil" (teste)
- CTA: Instagram → "Comenta 'AUTOMATICA' no DM" | LinkedIn → "Calendário nos comentários"
- Tracking: INSTA_OF102_v2, LI_OF102_case, TT_OF102_v1
```

### 06:00 - Geração + Agendamento
```
OrganicContentAgent gera:
- 3 Reels Instagram (roteiro + legenda + hashtags + visual)
- 1 Post LinkedIn (storytelling + carousel PDF + CTA comentário)
- 2 TikTok (roteiro 15s + hook + CTA bio)

Salva no Content Queue → Aprovação rápida (humano 5 min) → Agenda Buffer/Postgrain/Later
```

### 06:15 - Engajamento Programado
```
Agentes de engajamento (ou humano):
- Comentar 10 posts nichados no LinkedIn/Instagram
- Responder DMs pendentes (< 3 min)
- Entrar em 3 comunidades Reddit/Facebook + agregar valor
```

### Durante o Dia - Closer Orgânico
```
Lead comenta "AUTOMATICA" no Reels → DM automática boas-vindas → Closer assume:
"Oi! Vi que quer automatizar seu WhatsApp. Qual seu volume de leads/dia hoje?"
→ Diagnóstico 2 min → "Perfeito. O Plano Pro resolve isso com [benefício]. 
Cliente similar foi de 40% perda para 5% em 2 semanas. 
Mando o link de ativação com parcelamento 12x (condição Instagram)?
```

### 18:00 - Revenue Agent Check
```
OrgRevenueAgent roda:
- Instagram: 3 vendas OF-102 = R$ 2.991 | Tempo: 2h | ROAS orgânico: 14.2x ✓
- LinkedIn: 0 vendas, 15 cliques bio | Ação: testar novo ângulo amanhã
- TikTok: 1 venda OF-205 = R$ 497 | Tempo: 1h | ROAS: 6.8x (margem baixa) → pausar OF-205 no TikTok
- Alerta: OF-205 margem 12% < 25% guardrail → PAUSED automaticamente
```

### 20:00 - Próximo Dia Prep
```
Maestro gera context_version para amanhã:
- OF-102 permanece HERO
- OF-205 → DOWNSELL (apenas para quem não fecha OF-102)
- Novo hook TikTok: "erro #1 que faz perder venda no WhatsApp"
- Canal novo teste: Pinterest (pins diretos para checkout)
```

---

## 8. Migração Futura: Orgânico → Pago (Quando Quiser)

Quando tiver **dados orgânicos validados** (30+ dias, ROAS orgânico > 5x consistente):

| Dado Orgânico | Uso no Pago |
|---------------|-------------|
| Hooks vencedores por canal | Criativos Meta/Google/TikTok Ads |
| Ângulos de objeção tratados | Copy de anúncio + VSL |
| Perfil de lead que compra (ICP real) | Públicos Lookalike 1% + Interest |
| Ofertas com margem real > 30% | Hero offers nas campanhas |
| CAC orgânico (tempo) | Budget inicial = CAC orgânico × 3 (teste) |
| Canais orgânicos top | Placemements prioritários no Ads Manager |

**Vantagem:** Não "chuta" no escuro. Lança pago com **dados próprios de conversão**.

---

## 9. Arquivos de Implementação Necessários

```
workspace_trafego_pago/
├── agents/
│   ├── organic_content_agent.py
│   ├── organic_closer_agent.py
│   ├── organic_revenue_agent.py
│   └── organic_maestro_agent.py
├── workers/
│   ├── organic_ingestion.py
│   ├── organic_distributor.py
│   └── engagement_worker.py
├── tracking/
│   ├── organic_tracking.py
│   └── checkout_links.py
├── prompts/
│   ├── organic_content.yaml
│   ├── organic_closer.yaml
│   ├── organic_revenue.yaml
│   └── weekly_planning.yaml
├── safety/
│   ├── channel_limits.yaml
│   ├── compliance_checker.py
│   └── shadowban_detector.py
└── dashboards/
    └── organic_metrics.json (Grafana)
```

---

## 10. Próximo Passo Imediato

```bash
# 1. Escolha 3 canais iniciais (ex: Instagram Reels + LinkedIn + TikTok)
# 2. Configure tracking no Asaas/Stripe (externalReference/metadata)
# 3. Crie 1 conta "teste" por canal (ou use a sua com limites conservadores)
# 4. Rode Prompt 5.1 para gerar primeiros 3 conteúdos OF-102
# 5. Publique manualmente + responda TUDO na primeira hora
# 6. Monitore cliques/checkout por 48h
# 7. Se vender: escale. Se não: troque hook/canal.
# 8. Só então automatize com os agentes.
```

---

*Estratégia viva - Atualize `channel_limits.yaml` conforme mudanças de algoritmo/plataforma.*
*O motor diário (05:30) continua IDÊNTICO - só troca "Ads Sync" por "Organic Distributor".*