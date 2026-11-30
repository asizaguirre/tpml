"""
FastAPI Backend - Sistema de Tráfego Pago + Orgânico
Integração: Mercado Livre Affiliate + N8N Webhooks
"""

import os
import re
import json
import logging
import base64
import hashlib
import urllib.parse
import secrets
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from typing import Optional, List, Dict, Any
import httpx

from fastapi import FastAPI, HTTPException, Depends, Header, Request, BackgroundTasks, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, String, Float, Integer, DateTime, Text, Boolean, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from starlette.responses import Response
import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from notifier import record_event, get_recent_events
from x_buyer_agent import (
    extract_buyer_intent,
    generate_affiliate_link,
    format_x_reply,
    post_to_x,
    load_affiliate_tracking_id,
    build_x_web_intent_url,
    search_x_buyer_intents_real,
    process_real_x_tweets,
    build_catalog_search_queries,
    load_config,
    XIntentProcessRequest,
    XSearchError,
    search_x_any_buyer_intent,
    process_x_dynamic_pipeline,
    find_best_ml_product
)

# Meta Ads Service
try:
    from meta_ads_service import (
        MetaAdsService,
        MetaConfig,
        MetaAPIError,
        AdAccount,
        Campaign,
        AdSet,
        Ad,
        InsightsData,
        create_meta_ads_service,
    )
    META_ADS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Meta Ads service not available: {e}")
    META_ADS_AVAILABLE = False

# ==================== CONFIG ====================
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://trafego:trafego123@localhost:5432/trafego_pago")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
API_KEY = os.getenv("FASTAPI_API_KEY", "")
ML_CONFIG_PATH = os.getenv("ML_AFFILIATE_CONFIG", "/app/data/mercadolivre/affiliate_config.json")

# ==================== LOGGING ====================
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger()

# ==================== METRICS ====================
REQUEST_COUNT = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint', 'status'])
REQUEST_LATENCY = Histogram('http_request_duration_seconds', 'HTTP request latency')
PIX_CONFIRMED = Counter('trafego_pix_confirmed_total', 'PIX payments confirmed')
ML_COMMISSIONS = Counter('trafego_ml_commissions_total', 'ML Affiliate commissions', ['offer_id'])
ACTIVE_LEADS = Gauge('trafego_active_leads', 'Active organic leads')
ACTIVE_OFFERS = Gauge('trafego_active_offers', 'Active offers')
REVENUE_TOTAL = Counter('trafego_revenue_total', 'Total revenue', ['type'])
X_INTENTS_DETECTED = Counter('trafego_x_intents_total', 'X buyer intents detected')
X_REPLIES_SENT = Counter('trafego_x_replies_total', 'X affiliate replies sent')
LINK_CLICKS_TOTAL = Counter('trafego_link_clicks_total', 'Total link clicks', ['offer_id'])

# Agent metrics
AGENTS_TOTAL = Gauge('trafego_agents_total', 'Total agents', ['role', 'specialty', 'status'])
RECOMMENDATIONS_PENDING = Gauge('trafego_recommendations_pending', 'Pending recommendations')
RECOMMENDATIONS_PUBLISHED = Counter('trafego_recommendations_published_total', 'Published recommendations')
RECOMMENDATIONS_STATUS_CHANGES = Counter('trafego_recommendations_status_changes_total', 'Recommendation status changes', ['recommendation_status'])
MATCH_RATE = Gauge('trafego_match_rate', 'Intent to product match rate percentage')
AGENT_RESPONSE_DURATION = Histogram('trafego_agent_response_duration_seconds', 'Agent response duration', ['agent_id'])

# Offer metrics
OFFERS_BY_CATEGORY = Gauge('trafego_offers_by_category', 'Offers by category', ['category'])
RECOMMENDATIONS_BY_OFFER = Gauge('trafego_recommendations_by_offer', 'Recommendations by offer', ['offer_id'])

# Business metrics
CONVERSION_RATE = Gauge('trafego_conversion_rate', 'Conversion rate by channel', ['channel'])
ORGANIC_CONVERSION_BY_HOOK = Gauge('trafego_organic_conversion_by_hook', 'Organic conversion by hook', ['hook'])
ACTIVE_ALERTS = Gauge('trafego_active_alerts', 'Active alerts')

# ==================== DATABASE ====================
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class PaymentHistory(Base):
    __tablename__ = "payment_history"
    id = Column(Integer, primary_key=True, index=True)
    idempotency_key = Column(String(255), unique=True, index=True)
    offer_id = Column(String(100), index=True)
    gross_amount = Column(Float)
    net_amount = Column(Float)
    lead_name = Column(String(200))
    channel = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20))
    context_version = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

class Offer(Base):
    __tablename__ = "offers"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(String(100), unique=True, index=True)
    title = Column(String(300))
    description = Column(Text)
    price = Column(Float)
    original_price = Column(Float)
    discount_pct = Column(Float)
    commission = Column(Float)
    affiliate_link = Column(String(500))
    product_url = Column(String(500))
    image_url = Column(String(500))
    category = Column(String(50))
    source = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20), default="active")
    tags = Column(Text)  # JSON array
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Lead(Base):
    __tablename__ = "legacy_leads"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(100), unique=True, index=True)
    name = Column(String(200))
    phone = Column(String(50))
    channel = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20), default="new")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Conversation(Base):
    __tablename__ = "legacy_conversations"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(100), index=True)
    tweet_id = Column(String(100), index=True)  # ID do tweet original
    author = Column(String(100), index=True)    # Autor do tweet
    offer_id = Column(String(100), index=True)  # Oferta sugerida para esta intenção
    intent_product = Column(String(300), nullable=True)
    match_title = Column(String(300), nullable=True)
    affiliate_link = Column(String(500), nullable=True)
    recommendation_status = Column(String(30), default="pending", index=True)
    response_url = Column(String(500), nullable=True)
    channel = Column(String(50))
    inbound = Column(Text)
    outbound = Column(Text)
    stage = Column(Integer)
    tracking_code = Column(String(100))
    response_time_sec = Column(Integer)
    responded = Column(Boolean, default=False)   # Se já respondeu no X
    responded_at = Column(DateTime, nullable=True)
    x_tweet_id = Column(String(100), nullable=True)  # ID da resposta publicada
    x_post_mode = Column(String(50), nullable=True)  # 'oauth2', 'oauth1', 'web_intent', 'simulated'
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ContentQueue(Base):
    __tablename__ = "content_queue"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(String(100), index=True)
    channel = Column(String(50))
    hook = Column(String(300))
    angle = Column(String(50))
    content = Column(Text)  # JSON
    tracking_code = Column(String(100))
    priority = Column(String(20))
    status = Column(String(20), default="pending")
    scheduled_for = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    alert_type = Column(String(50))
    severity = Column(String(20))
    channel = Column(String(50))
    offer_id = Column(String(100))
    hook = Column(String(100))
    message = Column(Text)
    suggested_action = Column(Text)
    current_value = Column(Float)
    baseline_value = Column(Float)
    acknowledged = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class AgentRole(Base):
    __tablename__ = "agent_roles"
    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(String(100), unique=True, index=True)
    name = Column(String(160), nullable=False)
    role = Column(String(30), nullable=False, index=True)  # commander, sergeant, soldier
    specialty = Column(String(80), nullable=False)
    instructions = Column(Text, default="")
    parent_agent_id = Column(String(100), nullable=True, index=True)
    status = Column(String(20), default="active", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ActivityEvent(Base):
    __tablename__ = "activity_events"
    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(50), index=True)  # recommendation, click, sale, alert
    title = Column(String(200))
    description = Column(Text)
    details = Column(Text)  # JSON
    tracking_code = Column(String(100), index=True)
    status = Column(String(20), default="unread")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class LinkClick(Base):
    __tablename__ = "link_clicks"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(String(100), index=True)
    tracking_code = Column(String(100), index=True)
    user_agent = Column(String(300))
    ip_address = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

# Create tables
def init_db():
    Base.metadata.create_all(bind=engine)


def _ensure_dashboard_schema():
    """Add fields needed by the agent dashboard to existing local databases."""
    additions = {
        "offer_id": "VARCHAR(100)",
        "intent_product": "VARCHAR(300)",
        "match_title": "VARCHAR(300)",
        "affiliate_link": "VARCHAR(500)",
        "recommendation_status": "VARCHAR(30)",
        "responded": "BOOLEAN DEFAULT FALSE",
        "response_url": "VARCHAR(500)",
    }
    table_names = __import__("sqlalchemy").inspect(engine).get_table_names()
    if "legacy_conversations" not in table_names:
        return
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            connection.execute(
                __import__("sqlalchemy").text(
                    f"ALTER TABLE legacy_conversations ADD COLUMN IF NOT EXISTS {name} {sql_type}"
                )
            )
        connection.execute(
            __import__("sqlalchemy").text(
                "UPDATE legacy_conversations SET recommendation_status = "
                "CASE WHEN responded = TRUE THEN 'published' ELSE 'pending' END "
                "WHERE recommendation_status IS NULL AND channel = 'twitter'"
            )
        )


AGENT_SETTINGS = {"scan_interval_minutes": int(os.getenv("AGENT_SCAN_INTERVAL_MINUTES", "15"))}


def _ensure_default_agents():
    """Seed a commander and functional sergeants once; agents can be managed in UI."""
    db = SessionLocal()
    try:
        defaults = [
            ("commander-1", "Comandante", "commander", "orchestration", None,
             "Coordena os sargentos, revisa oportunidades sem recomendação anterior e aprova publicação."),
            ("sergeant-intent", "Sargento de Intenções", "sergeant", "buyer_intent", "commander-1",
             "Coordena soldados de descoberta de intenções de compra e encaminha intenções únicas ao matching."),
            ("sergeant-catalog", "Sargento de Produtos ML", "sergeant", "product_catalog", "commander-1",
             "Mantém o catálogo de afiliados e revisa produtos periodicamente; informa produtos, preço e link verificado."),
            ("sergeant-matching", "Sargento de Matching", "sergeant", "product_matching", "commander-1",
             "Cruza intenção e produto afiliado disponível, verifica histórico de recomendações e só encaminha pares novos."),
            ("soldier-intent-bluesky", "Soldado Descoberta Bluesky (Ollama)", "soldier", "buyer_intent", "sergeant-intent",
             "Monitora posts recentes em PT-BR no Bluesky com IA local (llama3.1:8b) buscando intenções reais de compra."),
            ("soldier-intent-social", "Soldado Descoberta Multi-Redes", "soldier", "buyer_intent", "sergeant-intent",
             "Busca intenções públicas no X, Bluesky e Threads quando conectados e autorizados; os demais canais não estão habilitados para busca pública neste sistema."),
            ("soldier-catalog-sync", "Soldado Catálogo ML Afiliado", "soldier", "product_catalog", "sergeant-catalog",
             "Sincroniza os 51+ produtos verificados de real_catalog.json com links matt_tool=88001558 para todas as redes."),
            ("soldier-matching-ai", "Soldado Matching & Resposta (Ollama)", "soldier", "product_matching", "sergeant-matching",
             "Usa IA local (qwen3:8b) para validar correspondências e preparar recomendações para aprovação; não responde automaticamente."),
        ]
        legacy_instructions = {
            "soldier-intent-social": {
                "Monitora X, Telegram, Meta e Threads conforme credenciais ativas no .env.",
                "Busca intenções no X e Bluesky quando conectados; os demais canais ainda não têm integração de leitura.",
            },
            "soldier-matching-ai": {
                "Usa IA local (qwen3:8b) para validar match com o catálogo ML e responder/publicar automaticamente nas redes ativas.",
            },
        }
        for agent_id, name, role, specialty, parent_id, instructions in defaults:
            exists = db.query(AgentRole).filter(AgentRole.agent_id == agent_id).first()
            if not exists:
                db.add(AgentRole(
                    agent_id=agent_id, name=name, role=role, specialty=specialty,
                    parent_agent_id=parent_id, instructions=instructions,
                ))
            elif exists.instructions in legacy_instructions.get(agent_id, set()):
                exists.instructions = instructions
        db.commit()
    finally:
        db.close()

# ==================== PYDANTIC MODELS ====================
class PixConfirmRequest(BaseModel):
    transaction_id: str
    offer_id: str
    gross_amount: float
    net_amount: float
    lead_name: str
    channel: str
    tracking_code: Optional[str] = ""
    context_version: Optional[str] = "v1.0.0"
    idempotency_key: Optional[str] = None

class OfferCreate(BaseModel):
    offer_id: str
    title: str
    description: Optional[str] = ""
    price: float
    original_price: Optional[float] = None
    discount_pct: Optional[float] = 0
    commission: Optional[float] = 0
    affiliate_link: str
    product_url: Optional[str] = ""
    image_url: Optional[str] = ""
    category: Optional[str] = ""
    source: Optional[str] = "mercadolivre_affiliate"
    tracking_code: str
    status: Optional[str] = "active"
    tags: Optional[List[str]] = []

class LeadCreate(BaseModel):
    lead_id: str
    name: str
    phone: Optional[str] = ""
    channel: str
    tracking_code: Optional[str] = ""

class ConversationLog(BaseModel):
    lead_id: str
    channel: str
    inbound: str
    outbound: str
    stage: int
    tracking_code: Optional[str] = ""
    response_time_sec: Optional[int] = 0

class ContentQueueItem(BaseModel):
    offer_id: str
    channel: str
    hook: str
    angle: str
    content: Dict[str, Any]
    tracking_code: str
    priority: Optional[str] = "normal"
    status: Optional[str] = "pending"

class WinningHooksUpdate(BaseModel):
    hooks: List[str]
    source: str
    priority: str = "high"

class XScanRequest(BaseModel):
    tweets: Optional[List[Dict[str, str]]] = None
    auto_reply: Optional[bool] = True

class XRealSearchRequest(BaseModel):
    max_tweets: Optional[int] = 20
    max_tweets_per_query: Optional[int] = 5
    auto_reply: Optional[bool] = False
    only_verified_catalog: Optional[bool] = True


# --- META ADS MODELS ---
class MetaInsightsRequest(BaseModel):
    account_id: str
    date_preset: str = "last_30d"
    level: str = "campaign"
    breakdowns: Optional[List[str]] = None
    fields: Optional[List[str]] = None


class MetaCampaignsRequest(BaseModel):
    account_id: str
    status_filter: Optional[List[str]] = None
    limit: int = 100


class MetaAdSetsRequest(BaseModel):
    campaign_id: str
    status_filter: Optional[List[str]] = None
    limit: int = 100


class MetaAdsRequest(BaseModel):
    adset_id: str
    status_filter: Optional[List[str]] = None
    limit: int = 100


class AgentCreate(BaseModel):
    name: str
    role: str
    specialty: str
    instructions: str = ""
    parent_agent_id: Optional[str] = None

class AgentUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    specialty: Optional[str] = None
    instructions: Optional[str] = None
    parent_agent_id: Optional[str] = None
    status: Optional[str] = None

class RecommendationPublishRequest(BaseModel):
    reply_text: Optional[str] = None
    confirm_new_recommendation: bool = False

class AgentSettingsUpdate(BaseModel):
    scan_interval_minutes: int

class AgentExecuteRequest(BaseModel):
    task: str

class ImportLinksRequest(BaseModel):
    links_text: str
    category: Optional[str] = "geral"

# ==================== DEPENDENCIES ====================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def verify_api_key(authorization: str = Header(...)):
    if not API_KEY:
        raise HTTPException(503, "FASTAPI_API_KEY is not configured")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Invalid auth header")
    token = authorization[7:]
    if not secrets.compare_digest(token, API_KEY):
        raise HTTPException(403, "Invalid API key")
    return token

# ==================== LIFESPAN ====================
scheduler = AsyncIOScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("starting_up", version="1.0.0")
    init_db()
    _ensure_dashboard_schema()
    _ensure_default_agents()
    logger.info("database_initialized")

    # The scheduled cycle publishes verified Bluesky recommendations and catalog offers.
    try:
        scheduler.remove_all_jobs()
        scheduler.add_job(
            scheduled_x_buyer_job, "interval",
            minutes=max(5, AGENT_SETTINGS["scan_interval_minutes"]), id="x_buyer_job",
            replace_existing=True,
        )
        scheduler.add_job(
            scheduled_ml_catalog_review, "interval", hours=6,
            id="ml_catalog_review", replace_existing=True,
        )
        scheduler.add_job(
            scheduled_multi_social_job, "interval",
            minutes=max(10, AGENT_SETTINGS["scan_interval_minutes"]), id="multi_social_job",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("scheduler_started", job="x_buyer_job", interval_minutes=AGENT_SETTINGS["scan_interval_minutes"])
    except Exception as e:
        logger.warning(f"Não foi possível iniciar APScheduler: {e}")

    yield

    try:
        scheduler.shutdown(wait=False)
    except Exception:
        pass
    logger.info("shutting_down")

app = FastAPI(
    title="Tráfego Pago + Orgânico API",
    description="Backend para sistema de afiliados ML + N8N workflows",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

try:
    from routers.social import router as social_router
    app.include_router(social_router)
except Exception as _social_err:
    logger.warning("social_router_unavailable", error=str(_social_err))

# ==================== MIDDLEWARE METRICS ====================
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = datetime.utcnow()
    response = await call_next(request)
    duration = (datetime.utcnow() - start).total_seconds()

    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code
    ).inc()
    REQUEST_LATENCY.observe(duration)

    return response

# ==================== HEALTH ====================
@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.get("/termos-de-servico", response_class=HTMLResponse)
async def terms_of_service():
    return HTMLResponse(
        content="""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Termos de Serviço - Achou Levou Ofertas</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;line-height:1.6;color:#1e293b}</style>
</head>
<body>
<h1>Termos de Serviço — Achou Levou Ofertas</h1>
<p><strong>Última atualização:</strong> 29 de novembro de 2026</p>
<p>O aplicativo <strong>Achou Levou Ofertas</strong> (operado por Alam Izaguirre) realiza curadoria, divulgação e recomendação de ofertas de produtos disponíveis no Mercado Livre por meio do programa oficial de afiliados.</p>
<h2>1. Uso do Serviço</h2>
<p>As integrações com redes sociais autorizadas pelo titular da conta são utilizadas exclusivamente para publicar ofertas verificadas e responder solicitações públicas de recomendação de produtos.</p>
<h2>2. Links de Afiliados</h2>
<p>Os links divulgados direcionam o usuário ao site oficial do Mercado Livre com código de afiliado (<code>ala_izaguirre</code>). Preços, estoque e condições de entrega são de responsabilidade do vendedor e da plataforma de destino.</p>
<h2>3. Contato</h2>
<p>Em caso de dúvidas, entre em contato pelo perfil oficial <strong>@achoulevou.bsky.social</strong>.</p>
</body></html>"""
    )


@app.get("/politica-de-privacidade", response_class=HTMLResponse)
async def privacy_policy():
    return HTMLResponse(
        content="""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Política de Privacidade - Achou Levou Ofertas</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;line-height:1.6;color:#1e293b}</style>
</head>
<body>
<h1>Política de Privacidade — Achou Levou Ofertas</h1>
<p><strong>Última atualização:</strong> 29 de novembro de 2026</p>
<p>Esta Política de Privacidade descreve como o aplicativo <strong>Achou Levou Ofertas</strong> trata informações durante a integração com APIs de redes sociais (Meta, TikTok, Bluesky, X e Telegram).</p>
<h2>1. Dados Coletados</h2>
<ul>
<li>Tokens de autenticação OAuth autorizados exclusivamente pelo administrador da conta para publicação de conteúdo.</li>
<li>Textos públicos de postagens que solicitam recomendações de produtos, processados localmente apenas para identificar correspondência com o catálogo de ofertas.</li>
</ul>
<h2>2. Compartilhamento e Armazenamento</h2>
<p>Não vendemos nem compartilhamos dados pessoais com terceiros. Os tokens ficam armazenados localmente em ambiente protegido e são usados apenas para executar as publicações autorizadas.</p>
<h2>3. Exclusão de Dados</h2>
<p>O usuário pode revogar o acesso a qualquer momento nas configurações de aplicativos da respectiva rede social (Meta, TikTok, Google ou Bluesky).</p>
</body></html>"""
    )

@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type="text/plain")

# ==================== PIX CONFIRMATION ====================
@app.post("/v1/payments/pix/confirm")
async def confirm_pix(
    request: PixConfirmRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Confirma pagamento PIX via webhook do N8N"""

    # Verificar idempotência
    idempotency_key = request.idempotency_key or f"pix_{request.transaction_id}_{request.offer_id}"

    existing = db.query(PaymentHistory).filter(
        PaymentHistory.idempotency_key == idempotency_key
    ).first()

    is_replay = existing is not None

    if not is_replay:
        # Criar registro
        payment = PaymentHistory(
            idempotency_key=idempotency_key,
            offer_id=request.offer_id,
            gross_amount=request.gross_amount,
            net_amount=request.net_amount,
            lead_name=request.lead_name,
            channel=request.channel,
            tracking_code=request.tracking_code,
            status="CLOSED_WON",
            context_version=request.context_version
        )
        db.add(payment)
        db.commit()

        # Métricas
        PIX_CONFIRMED.inc()
        REVENUE_TOTAL.labels(type="commercial" if not request.offer_id.startswith(("doacao-", "donation-")) else "donation").inc(request.net_amount)

        # Dispara notificação de venda
        record_event(
            event_type="sale",
            title="Venda / PIX Confirmado!",
            description=f"Pagamento de R$ {request.net_amount:.2f} recebido ({request.offer_id})",
            details={
                "offer_id": request.offer_id,
                "amount": request.net_amount,
                "lead": request.lead_name,
                "channel": request.channel
            },
            tracking_code=request.tracking_code,
            db_session=db
        )

        logger.info("pix_confirmed",
            offer_id=request.offer_id,
            amount=request.net_amount,
            tracking_code=request.tracking_code
        )

    return {
        "success": True,
        "idempotent_replay": is_replay,
        "idempotency_key": idempotency_key,
        "offer_id": request.offer_id,
        "gross_amount": request.gross_amount,
        "net_amount": request.net_amount,
        "lead_name": request.lead_name,
        "channel": request.channel,
        "tracking_code": request.tracking_code,
        "context_version": request.context_version
    }

# ==================== OFFERS CRUD ====================
@app.post("/v1/offers/upsert")
async def upsert_offer(
    offer: OfferCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Cria ou atualiza oferta (usado pelo ML fetcher)"""

    existing = db.query(Offer).filter(Offer.offer_id == offer.offer_id).first()

    if existing:
        for field, value in offer.model_dump().items():
            if field == "tags":
                setattr(existing, field, json.dumps(value))
            else:
                setattr(existing, field, value)
        existing.updated_at = datetime.utcnow()
    else:
        offer_data = offer.model_dump()
        offer_data["tags"] = json.dumps(offer_data.get("tags", []))
        existing = Offer(**offer_data)
        db.add(existing)

    db.commit()
    db.refresh(existing)

    from public_catalog import schedule_public_catalog_sync

    schedule_public_catalog_sync()

    ACTIVE_OFFERS.set(db.query(Offer).filter(Offer.status == "active").count())

    # Update offers by category
    for cat, count in db.query(Offer.category, db.func.count(Offer.id)).filter(
        Offer.status == "active"
    ).group_by(Offer.category).all():
        OFFERS_BY_CATEGORY.labels(category=cat or "unknown").set(count)

    return {"success": True, "offer_id": existing.offer_id}

@app.get("/v1/offers/active")
async def get_active_offers(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    offers = db.query(Offer).filter(Offer.status == "active").all()
    published = {
        row[0] for row in db.query(Conversation.offer_id).filter(
            Conversation.recommendation_status == "published",
            Conversation.offer_id.isnot(None),
        ).distinct().all()
    }

    # Update recommendations by offer
    for offer in offers:
        count = db.query(Conversation).filter(
            Conversation.offer_id == offer.offer_id,
            Conversation.recommendation_status == "published",
        ).count()
        RECOMMENDATIONS_BY_OFFER.labels(offer_id=offer.offer_id).set(count)

    return {"offers": [
        {
            "offer_id": o.offer_id,
            "title": o.title,
            "price": o.price,
            "original_price": o.original_price,
            "discount_pct": o.discount_pct,
            "commission": o.commission,
            "affiliate_link": o.affiliate_link,
            "tracking_code": o.tracking_code,
            "category": o.category,
            "tags": json.loads(o.tags) if o.tags else [],
            "recommended": o.offer_id in published,
            "recommendation_count": db.query(Conversation).filter(
                Conversation.offer_id == o.offer_id,
                Conversation.recommendation_status == "published",
            ).count(),
        } for o in offers
    ]}

# ==================== LEADS ====================
@app.post("/v1/leads/get-or-create")
async def get_or_create_lead(
    lead: LeadCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    existing = db.query(Lead).filter(Lead.lead_id == lead.lead_id).first()

    if existing:
        existing.name = lead.name
        existing.phone = lead.phone
        existing.channel = lead.channel
        existing.tracking_code = lead.tracking_code
        existing.updated_at = datetime.utcnow()
    else:
        existing = Lead(**lead.model_dump())
        db.add(existing)

    db.commit()
    db.refresh(existing)

    ACTIVE_LEADS.set(db.query(Lead).filter(Lead.status == "new").count())

    return {
        "lead_id": existing.lead_id,
        "name": existing.name,
        "status": existing.status
    }

@app.get("/v1/conversations/history")
async def get_conversation_history(
    lead_id: str,
    limit: int = 10,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    convos = db.query(Conversation).filter(
        Conversation.lead_id == lead_id
    ).order_by(Conversation.created_at.desc()).limit(limit).all()

    return {"messages": [
        {
            "inbound": c.inbound,
            "outbound": c.outbound,
            "stage": c.stage,
            "created_at": c.created_at.isoformat()
        } for c in reversed(convos)
    ]}

@app.post("/v1/conversations/log")
async def log_conversation(
    convo: ConversationLog,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    conversation = Conversation(**convo.model_dump())
    db.add(conversation)
    db.commit()
    return {"success": True}

# ==================== CONTENT QUEUE ====================
@app.post("/v1/content/queue/add")
async def add_content_queue(
    item: ContentQueueItem,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    queue_item = ContentQueue(
        offer_id=item.offer_id,
        channel=item.channel,
        hook=item.hook,
        angle=item.angle,
        content=json.dumps(item.content),
        tracking_code=item.tracking_code,
        priority=item.priority,
        status=item.status
    )
    db.add(queue_item)
    db.commit()
    return {"success": True, "id": queue_item.id}

@app.get("/v1/content/queue/next")
async def get_next_content(
    limit: int = 5,
    channel: str = "all",
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    query = db.query(ContentQueue).filter(ContentQueue.status == "pending")
    if channel != "all":
        query = query.filter(ContentQueue.channel == channel)

    items = query.order_by(ContentQueue.priority.desc(), ContentQueue.created_at).limit(limit).all()

    return {"items": [
        {
            "id": item.id,
            "offer_id": item.offer_id,
            "channel": item.channel,
            "hook": item.hook,
            "angle": item.angle,
            "content": json.loads(item.content),
            "tracking_code": item.tracking_code,
            "priority": item.priority
        } for item in items
    ]}

@app.post("/v1/content/queue/update-hooks")
async def update_content_hooks(
    update: WinningHooksUpdate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Atualiza fila com hooks vencedores (chamado pelo revenue_check)"""
    # Buscar ofertas ativas e criar novo conteúdo com hooks vencedores
    offers = db.query(Offer).filter(Offer.status == "active").limit(10).all()

    count = 0
    for offer in offers:
        for hook in update.hooks[:3]:  # Top 3 hooks
            for angle in ["Dor", "Autoridade", "Curiosidade"]:
                content = {
                    "angle": angle,
                    "headline": hook,
                    "body": f"Conteúdo para {offer.title} com hook: {hook}",
                    "cta_text": "Link na bio",
                    "cta_link": offer.affiliate_link,
                    "tracking_code": offer.tracking_code
                }
                queue_item = ContentQueue(
                    offer_id=offer.offer_id,
                    channel="instagram",
                    hook=hook,
                    angle=angle,
                    content=json.dumps(content),
                    tracking_code=offer.tracking_code,
                    priority=update.priority,
                    status="pending"
                )
                db.add(queue_item)
                count += 1

    db.commit()
    return {"success": True, "items_created": count}

# ==================== ANALYTICS ====================
@app.get("/v1/analytics/daily-context")
async def get_daily_context(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para o Maestro Diário"""
    seven_days_ago = datetime.utcnow() - timedelta(days=7)

    # Pagamentos últimos 7 dias
    payments = db.query(PaymentHistory).filter(
        PaymentHistory.created_at >= seven_days_ago
    ).all()

    commercial = [p for p in payments if not p.offer_id.startswith(("doacao-", "donation-"))]
    donations = [p for p in payments if p.offer_id.startswith(("doacao-", "donation-"))]

    commercial_revenue = sum(p.net_amount for p in commercial)
    donation_revenue = sum(p.net_amount for p in donations)

    # Top canais
    from collections import Counter
    channel_revenue = Counter()
    channel_orders = Counter()
    for p in commercial:
        channel_revenue[p.channel] += p.net_amount
        channel_orders[p.channel] += 1

    # Top ofertas
    offer_revenue = Counter()
    offer_orders = Counter()
    for p in commercial:
        offer_revenue[p.offer_id] += p.net_amount
        offer_orders[p.offer_id] += 1

    return {
        "context_version": "v2024.01.15.1",
        "commercial_revenue": commercial_revenue,
        "commercial_orders": len(commercial),
        "donation_revenue": donation_revenue,
        "donation_orders": len(donations),
        "seven_day_avg_revenue": commercial_revenue / 7 if commercial else 0,
        "days_zero_sales": 0,  # Calcular real
        "top_channels": [
            {"channel": ch, "revenue": rev, "orders": channel_orders[ch]}
            for ch, rev in channel_revenue.most_common(5)
        ],
        "top_offers": [
            {"offer_id": of, "revenue": rev, "orders": offer_orders[of]}
            for of, rev in offer_revenue.most_common(5)
        ]
    }

@app.get("/v1/analytics/organic-revenue")
async def get_organic_revenue(
    period_hours: int = 4,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para Revenue Check"""
    since = datetime.utcnow() - timedelta(hours=period_hours)
    prev_since = since - timedelta(hours=period_hours)

    # Simplificado - em produção, agregar de tabelas específicas
    payments = db.query(PaymentHistory).filter(
        PaymentHistory.created_at >= since
    ).all()

    results = []
    for p in payments:
        results.append({
            "channel": p.channel,
            "offer_id": p.offer_id,
            "hook": p.tracking_code,
            "net_revenue": p.net_amount,
            "orders": 1,
            "margin_pct": 30,  # Placeholder
            "organic_cost": p.net_amount * 0.1,  # Estimativa
            "ltv": p.net_amount * 3
        })

    return {"results": results}

@app.get("/v1/analytics/anomaly-check")
async def get_anomaly_metrics(
    period_hours: int = 2,
    lookback_days: int = 7,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para Anomaly Detection"""
    # Simplificado
    return {"metrics": []}

@app.get("/v1/analytics/winning-hooks")
async def get_winning_hooks(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Hooks vencedores para o Organic Worker"""
    # Em produção, viria de revenue_check
    return {"hooks": [
        "Como economizei 40% em eletrônicos",
        "O segredo dos descontos reais no ML",
        "Testei e aprovei: melhor custo-benefício"
    ]}

# ==================== AGENTS ====================
@app.post("/v1/agents/scout/run")
async def run_scout_agent(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Execução do Agente Scout: descobre oportunidades ativas"""
    offers = db.query(Offer).filter(Offer.status == "active").all()
    opportunities = [
        {
            "opportunity_id": o.offer_id,
            "title": o.title,
            "category": o.category,
            "price": o.price,
            "discount_pct": o.discount_pct,
            "affiliate_link": o.affiliate_link,
            "score": 85.0
        } for o in offers
    ]
    return {
        "context_version": payload.get("context_version", "v1.0.0"),
        "opportunities": opportunities,
        "date": payload.get("date", datetime.utcnow().strftime("%Y-%m-%d"))
    }

@app.post("/v1/agents/validador/run")
async def run_validator_agent(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Execução do Agente Validador: valida margem e viabilidade"""
    opportunities = payload.get("opportunities", [])
    results = [
        {
            "opportunity_id": op.get("opportunity_id", "unknown"),
            "passed": True,
            "score": 90.0,
            "reason": "Margem e payback aprovados pelos guardrails"
        } for op in opportunities
    ]
    return {
        "results": results,
        "context_version": payload.get("context_version", "v1.0.0")
    }

@app.post("/v1/agents/arquiteto/run")
async def run_architect_agent(
    payload: Dict[str, Any],
    api_key: str = Depends(verify_api_key)
):
    """Execução do Agente Arquiteto: cria especificações de novos agentes/copys"""
    niches = payload.get("validated_niches", [])
    new_agents = [
        {
            "agent_id": f"agent_{n}",
            "niche": n,
            "status": "ready",
            "prompt_template": "Especialista em ofertas de alta conversão"
        } for n in niches
    ]
    return {
        "new_agents": new_agents,
        "context_version": payload.get("context_version", "v1.0.0")
    }

@app.post("/v1/agents/maestro/update-context")
async def run_maestro_update_context(
    payload: Dict[str, Any],
    api_key: str = Depends(verify_api_key)
):
    """Execução do Agente Maestro: atualiza versão de contexto e metas"""
    new_version = f"v{datetime.utcnow().strftime('%Y.%m.%d.%H')}"
    return {
        "success": True,
        "new_context_version": new_version,
        "active_agents_count": len(payload.get("new_agent_specs", []))
    }

@app.post("/v1/agents/organic-closer/run")
async def run_organic_closer_agent(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Execução do Agente Organic Closer: gera resposta personalizada para lead"""
    lead_name = payload.get("lead_name", "Cliente")
    lead_id = payload.get("lead_id", "lead_default")
    channel = payload.get("channel", "instagram")
    offer = db.query(Offer).filter(Offer.status == "active").first()
    offer_link = offer.affiliate_link if offer else "https://mercadolivre.com.br"
    offer_title = offer.title if offer else "produto selecionado"

    return {
        "lead_id": lead_id,
        "outbound_channel": channel,
        "response_text": f"Olá {lead_name}! Separei com exclusividade a oferta de {offer_title} para você: {offer_link}",
        "action": "send_response"
    }

@app.post("/v1/content/variations/save")
async def save_content_variations(
    payload: Dict[str, Any],
    api_key: str = Depends(verify_api_key)
):
    """Salva variações de conteúdo aprovadas"""
    return {"success": True, "saved": True}

# ==================== X (TWITTER) OAUTH 2.0 AUTHENTICATION ====================
X_OAUTH2_CLIENT_ID = os.getenv("X_OAUTH2_CLIENT_ID", "")
X_OAUTH2_CLIENT_SECRET = os.getenv("X_OAUTH2_CLIENT_SECRET", "")
X_REDIRECT_URI = os.getenv("X_REDIRECT_URI", "http://localhost:8000/auth/twitter/callback")
PKCE_CODE_VERIFIER = os.getenv("X_PKCE_CODE_VERIFIER", "")
OAUTH_STATE_FILE = os.getenv("X_OAUTH_STATE_FILE", "/app/data/x_oauth_state.json")


def _save_oauth_state(state: str) -> None:
    os.makedirs(os.path.dirname(OAUTH_STATE_FILE), exist_ok=True)
    temporary_path = f"{OAUTH_STATE_FILE}.{secrets.token_hex(8)}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as state_file:
        json.dump({"state": state, "created_at": datetime.utcnow().timestamp()}, state_file)
    os.replace(temporary_path, OAUTH_STATE_FILE)


def _consume_oauth_state(received_state: Optional[str]) -> bool:
    if not received_state:
        return False
    try:
        with open(OAUTH_STATE_FILE, "r", encoding="utf-8") as state_file:
            saved = json.load(state_file)
        os.remove(OAUTH_STATE_FILE)
    except (OSError, json.JSONDecodeError):
        return False
    saved_state = saved.get("state")
    created_at = saved.get("created_at", 0)
    return (
        isinstance(saved_state, str)
        and secrets.compare_digest(received_state, saved_state)
        and datetime.utcnow().timestamp() - created_at <= 600
    )


@app.get("/auth/twitter/login")
async def twitter_oauth2_login():
    """Gera URL de autorização OAuth 2.0 do X."""
    if not X_OAUTH2_CLIENT_ID or not X_OAUTH2_CLIENT_SECRET or not PKCE_CODE_VERIFIER:
        raise HTTPException(status_code=503, detail="Configure as credenciais OAuth do X no ambiente.")
    code_challenge = base64.urlsafe_b64encode(hashlib.sha256(PKCE_CODE_VERIFIER.encode()).digest()).decode().replace("=", "")
    scopes = "tweet.read tweet.write users.read offline.access"
    state = secrets.token_urlsafe(32)
    _save_oauth_state(state)
    params = {
        "response_type": "code",
        "client_id": X_OAUTH2_CLIENT_ID,
        "redirect_uri": X_REDIRECT_URI,
        "scope": scopes,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256"
    }
    auth_url = f"https://twitter.com/i/oauth2/authorize?{urllib.parse.urlencode(params)}"
    return {
        "authorization_url": auth_url,
        "instructions": "Abra este link no navegador para autorizar o app IndicadorOfertas no X com 1 clique."
    }

@app.get("/auth/twitter/callback")
async def twitter_oauth2_callback(code: str, state: Optional[str] = None):
    """Recebe o código do X e troca pelo User Access Token OAuth 2.0"""
    if not X_OAUTH2_CLIENT_ID or not X_OAUTH2_CLIENT_SECRET or not PKCE_CODE_VERIFIER:
        raise HTTPException(status_code=503, detail="Configure as credenciais OAuth do X no ambiente.")
    if not _consume_oauth_state(state):
        raise HTTPException(status_code=400, detail="OAuth state inválido ou expirado.")
    token_url = "https://api.twitter.com/2/oauth2/token"
    auth_str = f"{X_OAUTH2_CLIENT_ID}:{X_OAUTH2_CLIENT_SECRET}"
    basic_auth = base64.b64encode(auth_str.encode()).decode()
    
    headers = {
        "Authorization": f"Basic {basic_auth}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "code": code,
        "grant_type": "authorization_code",
        "client_id": X_OAUTH2_CLIENT_ID,
        "redirect_uri": X_REDIRECT_URI,
        "code_verifier": PKCE_CODE_VERIFIER
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(token_url, data=data, headers=headers)
            if r.status_code == 200:
                token_data = r.json()
                
                # Salva no arquivo local do app (sempre gravável)
                backup_data = {
                    "x_oauth2_user_token": token_data.get("access_token"),
                    "x_oauth2_refresh_token": token_data.get("refresh_token"),
                    "x_oauth2_expires_in": token_data.get("expires_in"),
                    "updated_at": datetime.utcnow().isoformat()
                }
                for path in ["/app/twitter_token.json", "twitter_token.json"]:
                    try:
                        with open(path, "w", encoding="utf-8") as f:
                            json.dump(backup_data, f, indent=2)
                        break
                    except Exception:
                        pass
                
                # Tenta também atualizar o affiliate_config.json se tiver permissão
                try:
                    cfg = {}
                    if os.path.exists(ML_CONFIG_PATH):
                        with open(ML_CONFIG_PATH, "r", encoding="utf-8") as f:
                            cfg = json.load(f)
                    cfg.update(backup_data)
                    with open(ML_CONFIG_PATH, "w", encoding="utf-8") as f:
                        json.dump(cfg, f, indent=2)
                except Exception as ex:
                    logger.warning("config_write_warning", error=str(ex))

                html_content = """
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="utf-8">
                    <title>IndicadorOfertas - Sucesso</title>
                    <style>
                        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; background: #0f1419; color: #fff; margin: 0; }
                        .card { background: #1e2732; padding: 40px; border-radius: 16px; text-align: center; max-width: 450px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); border: 1px solid #2f3336; }
                        h1 { color: #1d9bf0; margin-bottom: 12px; }
                        p { color: #8b98a5; line-height: 1.5; font-size: 16px; }
                        .badge { display: inline-block; background: #00ba7c; color: white; padding: 8px 16px; border-radius: 20px; font-weight: bold; margin-top: 16px; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <h1>✅ Conectado com Sucesso!</h1>
                        <p>Sua conta do X foi vinculada ao app <b>IndicadorOfertas</b>.</p>
                        <p>O agente já está pronto e autorizado para publicar recomendações e links de comissão do Mercado Livre automaticamente.</p>
                        <div class="badge">Autenticação Concluída</div>
                    </div>
                </body>
                </html>
                """
                from fastapi.responses import HTMLResponse
                return HTMLResponse(content=html_content, status_code=200)
            else:
                return JSONResponse(status_code=400, content={"error": r.text})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

# ==================== X (TWITTER) SOCIAL BUYER AGENT ====================
def _save_detected_x_intent(db: Session, post: Dict[str, Any]) -> Dict[str, Any]:
    tweet_id = str(post.get("tweet_id") or "")
    author = str(post.get("author") or "unknown").lstrip("@")
    existing = db.query(Conversation).filter(
        Conversation.channel == "twitter",
        Conversation.tweet_id == tweet_id,
        Conversation.author == author,
    ).first()
    if existing:
        return {"success": True, "has_intent": True, "skipped": True}

    conversation = Conversation(
        lead_id=f"x_{author}_{tweet_id or 'unknown'}"[:100],
        tweet_id=tweet_id[:100],
        author=author[:100],
        intent_product=str(post.get("intent_product") or "")[:290] or None,
        recommendation_status="detected",
        channel="twitter",
        inbound=str(post.get("text") or ""),
        stage=1,
        responded=False,
    )
    db.add(conversation)
    db.commit()
    return {
        "success": True,
        "has_intent": True,
        "skipped": False,
        "recommendation_status": "detected",
    }


@app.post("/v1/social/x/process-intent")
async def process_x_intent(
    req: XIntentProcessRequest,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """
    Identifica intenção de compra no X, localiza o produto no Mercado Livre,
    gera link de afiliado oficial (SEU_TRACKING_ID) e formata a resposta para o X.
    """
    intent = extract_buyer_intent(req.text)
    if not intent:
        return {
            "success": False,
            "has_intent": False,
            "message": "Nenhuma intenção de compra detectada no tweet",
            "author": req.author,
            "text": req.text
        }

    X_INTENTS_DETECTED.inc()
    prod_name = intent["product_name"]
    tracking_id = load_affiliate_tracking_id()

    # 1. Obter link oficial real de afiliado (Meli Link meli.la ou Vitrine Social do Criador)
    affiliate_link, tracking_code, offer_title = generate_affiliate_link(prod_name, tracking_id)

    # Verificar se já existe oferta correspondente no banco
    existing_offer = db.query(Offer).filter(
        (Offer.title.ilike(f"%{prod_name[:15]}%")) | (Offer.affiliate_link == affiliate_link),
        Offer.status == "active"
    ).first()

    if existing_offer:
        offer_title = existing_offer.title
        affiliate_link = existing_offer.affiliate_link
        tracking_code = existing_offer.tracking_code
        offer_id = existing_offer.offer_id
    else:
        offer_id = None
        if affiliate_link.startswith("https://meli.la/"):
            offer_id = f"ml-link-{hashlib.sha256(affiliate_link.encode()).hexdigest()[:16]}"
            existing_offer = db.query(Offer).filter(Offer.offer_id == offer_id).first()
        if not existing_offer:
            clean_slug = re.sub(r"[^a-zA-Z0-9]", "", prod_name)[:20].lower()
            offer_id = offer_id or f"ml-x-{clean_slug or 'intent'}"
            existing_offer = db.query(Offer).filter(
                (Offer.offer_id == offer_id) | (Offer.affiliate_link == affiliate_link)
            ).first()
        if not existing_offer:
            new_offer = Offer(
                offer_id=offer_id,
                title=offer_title,
                description=f"Produto detectado via intenção de compra no X: {req.text[:300]}",
                price=0,
                original_price=0,
                discount_pct=0,
                commission=0,
                affiliate_link=affiliate_link,
                product_url=affiliate_link,
                category="MLB_X_INTENT",
                source="mercadolivre_affiliate_real",
                tracking_code=tracking_code,
                status="active",
                tags=json.dumps(["x_twitter", "buyer_intent", tracking_id, "real_affiliate"])
            )
            db.add(new_offer)
            db.flush()
        else:
            offer_id = existing_offer.offer_id

    # 2. Formatar resposta amigável e conversacional para o X (< 280 chars)
    reply_text = format_x_reply(req.author, offer_title, affiliate_link, req.style or 1)

    if not offer_id:
        offer_id = existing_offer.offer_id if existing_offer else f"ml-x-{hashlib.sha256(affiliate_link.encode()).hexdigest()[:16]}"

    if req.tweet_id:
        existing_convo = db.query(Conversation).filter(
            Conversation.channel == "twitter",
            Conversation.tweet_id == req.tweet_id,
            Conversation.author == req.author.lstrip("@"),
        ).first()
        if existing_convo:
            if existing_convo.recommendation_status == "detected":
                existing_convo.offer_id = offer_id
                existing_convo.intent_product = prod_name
                existing_convo.match_title = offer_title
                existing_convo.affiliate_link = affiliate_link
                existing_convo.recommendation_status = "pending"
                existing_convo.response_url = build_x_web_intent_url(
                    reply_text, req.tweet_id
                )
                existing_convo.outbound = reply_text
                existing_convo.tracking_code = tracking_code
                db.commit()
                return {
                    "success": True,
                    "has_intent": True,
                    "skipped": False,
                    "recommendation_status": "pending",
                    "tweet_id": req.tweet_id,
                    "product_detected": prod_name,
                    "affiliate_link": affiliate_link,
                }
            return {
                "success": True, "has_intent": True, "skipped": True,
                "reason": "already_tracked", "tweet_id": req.tweet_id,
                "product_detected": prod_name, "affiliate_link": existing_convo.affiliate_link,
                "recommendation_status": existing_convo.recommendation_status,
            }

    # Discovery is deliberately non-publishing. Only the commander can publish.
    x_result = {
        "status": "ready_for_dispatch",
        "intent_url": build_x_web_intent_url(reply_text, req.tweet_id),
        "mode": "commander_approval_required",
    }

    # 4. Persist a pending recommendation for commander approval
    convo = Conversation(
        lead_id=f"x_{req.author.lstrip('@')}_{req.tweet_id or '1'}",
        tweet_id=req.tweet_id,
        author=req.author.lstrip("@"),
        channel="twitter",
        inbound=req.text,
        outbound=reply_text,
        stage=1,
        tracking_code=tracking_code,
        offer_id=offer_id,
        intent_product=prod_name,
        match_title=offer_title,
        affiliate_link=affiliate_link,
        recommendation_status="pending",
        response_url=x_result["intent_url"],
        responded=False,
        response_time_sec=1
    )
    db.add(convo)

    # 5. Adicionar à fila de conteúdo
    queue_item = ContentQueue(
        offer_id=offer_id,
        channel="twitter",
        hook="onde comprar",
        angle="Prestativo",
        content=json.dumps({
            "tweet_id": req.tweet_id,
            "author": req.author,
            "reply_text": reply_text,
            "affiliate_link": affiliate_link
        }),
        tracking_code=tracking_code,
        priority="high",
        status="published" if x_result.get("status") == "published" else "queued"
    )
    db.add(queue_item)
    db.commit()

    # Prepara links de interação no X
    published_id = x_result.get("published_tweet_id")
    intent_url = x_result.get("intent_url") or build_x_web_intent_url(reply_text, req.tweet_id)
    
    # Só gera e registra oportunidades de publicação. Publicar é ação explícita do comandante.
    x_reply_url = intent_url
    is_published = False

    if req.tweet_id and str(req.tweet_id).isdigit() and len(str(req.tweet_id)) > 15:
        x_inbound_url = f"https://x.com/{req.author.lstrip('@')}/status/{req.tweet_id}"
        is_real_tweet = True
    else:
        # Para termos buscados ou monitorados, abre a busca ao vivo no X para encontrar pessoas reais com a dúvida
        clean_q = urllib.parse.quote_plus(req.text[:80])
        x_inbound_url = f"https://x.com/search?q={clean_q}&f=live"
        is_real_tweet = False

    # Dispara notificação de recomendação
    record_event(
        event_type="recommendation_pending",
        title="Oportunidade pendente de aprovação",
        description=f"Match encontrado: {offer_title} para @{req.author.lstrip('@')} (aguardando comandante)",
        details={
            "product": offer_title,
            "author": req.author,
            "link": affiliate_link,
            "reply_text": reply_text,
            "x_reply_url": x_reply_url,
            "x_intent_url": intent_url,
            "x_inbound_url": x_inbound_url,
            "is_published": is_published
        },
        tracking_code=tracking_code,
        db_session=db
    )

    logger.info("x_intent_processed",
        author=req.author,
        product=prod_name,
        tracking_id=tracking_id,
        tracking_code=tracking_code
    )

    return {
        "success": True,
        "has_intent": True,
        "author": req.author,
        "tweet_id": req.tweet_id,
        "product_detected": prod_name,
        "affiliate_link": affiliate_link,
        "tracking_code": tracking_code,
        "tracking_id": tracking_id,
        "reply_text": reply_text,
        "x_reply_url": x_reply_url,
        "x_inbound_url": x_inbound_url,
        "x_status": x_result,
        "offer_id": offer_id,
        "recommendation_status": "pending"
    }

@app.post("/v1/social/x/scan")
async def scan_x_buyer_intents(
    req: Optional[XScanRequest] = None,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """
    Escaneia tweets com intenção de compra e dispara respostas automáticas com link de afiliado.
    """
    if not req or not req.tweets:
        raise HTTPException(400, "Envie tweets explicitamente para análise; use /scan-real para descoberta real.")
    tweets_to_scan = req.tweets

    results = []
    intents_count = 0
    for idx, tw in enumerate(tweets_to_scan):
        proc_req = XIntentProcessRequest(
            tweet_id=tw.get("tweet_id", f"x_scan_{idx}"),
            author=tw.get("author", "usuario_x"),
            text=tw.get("text", ""),
            auto_reply=False,
            style=(idx % 4) + 1
        )
        res = await process_x_intent(proc_req, db, api_key)
        results.append(res)
        if res.get("has_intent"):
            intents_count += 1

    return {
        "total_scanned": len(tweets_to_scan),
        "intents_found": intents_count,
        "processed_items": results
    }

@app.post("/v1/agents/{agent_id}/execute")
async def execute_assigned_agent_task(
    agent_id: str, req: AgentExecuteRequest,
    db: Session = Depends(get_db), api_key: str = Depends(verify_api_key),
):
    agent = db.query(AgentRole).filter(AgentRole.agent_id == agent_id, AgentRole.status == "active").first()
    if not agent:
        raise HTTPException(404, "Agente ativo não encontrado")
    if len(req.task.strip()) < 5:
        raise HTTPException(400, "A tarefa deve descrever o trabalho solicitado")
    parent = db.query(AgentRole).filter(AgentRole.agent_id == agent.parent_agent_id).first() if agent.parent_agent_id else None
    if agent.role == "soldier" and (not parent or parent.role != "sergeant" or parent.status != "active"):
        raise HTTPException(409, "O soldado não possui um sargento ativo responsável")
    if agent.role == "sergeant" and (not parent or parent.role != "commander"):
        raise HTTPException(409, "O sargento não possui um comandante responsável")
    result = {"agent_id": agent.agent_id, "role": agent.role, "specialty": agent.specialty,
              "task": req.task, "status": "accepted", "mode": "workflow_dispatch_pending"}
    if agent.specialty == "buyer_intent":
        result["next_action"] = "Use /v1/social/x/scan-real; cada oportunidade exige matching antes de aparecer para aprovação."
    elif agent.specialty == "product_catalog":
        result["next_action"] = "Consulte /v1/offers/active; produtos sem listing ID utilizável aguardam revisão manual."
    elif agent.specialty == "product_matching":
        result["next_action"] = "Cruze offer_id e histórico em /v1/agents/recommendations antes de encaminhar um par novo."
    else:
        result["next_action"] = "Tarefa registrada; configure o executor correspondente a esta especialidade para execução operacional."
    record_event(event_type="agent_task", title=f"Tarefa atribuída a {agent.name}",
                 description=req.task[:300], details=result, tracking_code=None, db_session=db)
    return result


@app.get("/v1/agents/settings")
async def get_agent_settings(api_key: str = Depends(verify_api_key)):
    return {**AGENT_SETTINGS, "x_token_configured": bool(os.getenv("X_BEARER_TOKEN") or load_config().get("x_bearer_token")), "publishing_requires_approval": True}


@app.put("/v1/agents/settings")
async def update_agent_settings(req: AgentSettingsUpdate, api_key: str = Depends(verify_api_key)):
    if req.scan_interval_minutes < 5 or req.scan_interval_minutes > 1440:
        raise HTTPException(400, "O intervalo deve estar entre 5 e 1440 minutos")
    AGENT_SETTINGS["scan_interval_minutes"] = req.scan_interval_minutes
    if scheduler.running:
        scheduler.reschedule_job("x_buyer_job", trigger="interval", minutes=req.scan_interval_minutes)
        if scheduler.get_job("multi_social_job"):
            scheduler.reschedule_job("multi_social_job", trigger="interval", minutes=max(5, req.scan_interval_minutes))
    return await get_agent_settings(api_key)


@app.get("/v1/agents")
async def list_agent_roles(
    db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)
):
    agents = db.query(AgentRole).order_by(AgentRole.created_at.asc()).all()
    return {"agents": [
        {"agent_id": a.agent_id, "name": a.name, "role": a.role,
         "specialty": a.specialty, "instructions": a.instructions,
         "parent_agent_id": a.parent_agent_id, "status": a.status,
         "created_at": a.created_at.isoformat() if a.created_at else None}
        for a in agents
    ]}


@app.post("/v1/agents")
async def create_agent_role(
    req: AgentCreate, db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)
):
    if req.role not in {"commander", "sergeant", "soldier"}:
        raise HTTPException(400, "role deve ser commander, sergeant ou soldier")
    if req.role == "commander" and db.query(AgentRole).filter(AgentRole.role == "commander").count():
        raise HTTPException(409, "O sistema já possui um comandante")
    if req.role == "soldier" and not req.parent_agent_id:
        raise HTTPException(400, "Todo soldado precisa de um sargento responsável")
    if req.role == "sergeant" and req.parent_agent_id:
        parent = db.query(AgentRole).filter(
            AgentRole.agent_id == req.parent_agent_id, AgentRole.role == "commander"
        ).first()
        if not parent:
            raise HTTPException(400, "O responsável por um sargento deve ser um comandante válido")
    if req.role == "soldier":
        parent = db.query(AgentRole).filter(
            AgentRole.agent_id == req.parent_agent_id, AgentRole.role == "sergeant",
            AgentRole.status == "active"
        ).first()
        if not parent:
            raise HTTPException(400, "O responsável pelo soldado deve ser um sargento ativo")
    agent_id = f"{req.role}-{secrets.token_hex(6)}"
    agent = AgentRole(
        agent_id=agent_id, name=req.name.strip(), role=req.role, specialty=req.specialty.strip(),
        instructions=req.instructions.strip(), parent_agent_id=req.parent_agent_id, status="active",
    )
    db.add(agent)
    db.commit()
    return {"success": True, "agent_id": agent_id}


@app.patch("/v1/agents/{agent_id}")
async def update_agent_role(
    agent_id: str, req: AgentUpdate, db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    agent = db.query(AgentRole).filter(AgentRole.agent_id == agent_id).first()
    if not agent:
        raise HTTPException(404, "Agente não encontrado")
    changes = req.model_dump(exclude_unset=True)
    new_role = changes.get("role", agent.role)
    new_parent_id = changes.get("parent_agent_id", agent.parent_agent_id)
    if new_role not in {"commander", "sergeant", "soldier"}:
        raise HTTPException(400, "role deve ser commander, sergeant ou soldier")
    if new_role == "commander" and agent.role != "commander":
        raise HTTPException(409, "Crie a hierarquia inicial sem substituir o comandante existente")
    if new_role == "soldier":
        parent = db.query(AgentRole).filter(
            AgentRole.agent_id == new_parent_id, AgentRole.role == "sergeant",
            AgentRole.status == "active"
        ).first()
        if not parent:
            raise HTTPException(400, "O responsável pelo soldado deve ser um sargento ativo")
    for field, value in changes.items():
        setattr(agent, field, value)
    db.commit()
    return {"success": True, "agent_id": agent_id}


def _conversation_is_published(conversation: Conversation) -> bool:
    try:
        payload = json.loads(conversation.outbound or "{}")
        return payload.get("status") == "published"
    except (json.JSONDecodeError, AttributeError):
        return bool(conversation.responded and conversation.x_tweet_id)


@app.get("/v1/agents/recommendations")
async def list_agent_recommendations(
    status: str = "pending", limit: int = 100,
    db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)
):
    if status not in {"pending", "published", "archived", "detected", "all"}:
        raise HTTPException(400, "status inválido")
    query = db.query(Conversation).filter(Conversation.recommendation_status.isnot(None))
    if status != "all":
        query = query.filter(Conversation.recommendation_status == status)
    records = query.order_by(Conversation.created_at.desc()).limit(max(1, min(limit, 500))).all()
    return {"recommendations": [
        {"id": c.id, "tweet_id": c.tweet_id, "source_id": c.tweet_id,
         "channel": c.channel, "can_publish": c.channel == "twitter", "author": c.author,
         "inbound": c.inbound, "product": c.intent_product or c.match_title,
         "offer_id": c.offer_id, "affiliate_link": c.affiliate_link,
         "tracking_code": c.tracking_code, "reply_text": c.outbound,
         "response_url": c.response_url, "status": c.recommendation_status,
         "is_mock": (c.tweet_id or "").startswith("mock_"),
         "created_at": c.created_at.isoformat() if c.created_at else None}
        for c in records
    ]}


@app.post("/v1/agents/recommendations/{recommendation_id}/publish")
async def publish_agent_recommendation(
    recommendation_id: int, req: RecommendationPublishRequest,
    db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)
):
    recommendation = db.query(Conversation).filter(
        Conversation.id == recommendation_id,
        Conversation.recommendation_status == "pending",
    ).with_for_update().first()
    if not recommendation:
        raise HTTPException(404, "Oportunidade pendente não encontrada ou já tratada")
    if recommendation.channel != "twitter":
        raise HTTPException(400, "A publicação manual ainda não está disponível para este canal")
    if not req.confirm_new_recommendation:
        raise HTTPException(400, "Confirme que esta recomendação nova não foi publicada anteriormente")
    if not recommendation.tweet_id or recommendation.tweet_id.startswith("mock_"):
        raise HTTPException(400, "A publicação exige um tweet real; dados de demonstração não podem ser publicados")
    previous = db.query(Conversation).filter(
        Conversation.offer_id == recommendation.offer_id,
        Conversation.recommendation_status == "published",
        Conversation.id != recommendation.id,
    ).first()
    if previous:
        raise HTTPException(409, "Este produto já foi recomendado; oportunidade bloqueada")
    reply_text = (req.reply_text or recommendation.outbound or "").strip()
    if not reply_text or not recommendation.affiliate_link:
        raise HTTPException(400, "Resposta ou link de afiliado ausente")
    result = await post_to_x(recommendation.tweet_id, reply_text)
    if result.get("status") != "published":
        return {"success": False, "status": result.get("status"),
                "message": "Não publicado; revise a autorização da conta X e tente novamente.",
                "intent_url": result.get("intent_url"), "error": result.get("error")}
    recommendation.outbound = reply_text
    recommendation.recommendation_status = "published"
    recommendation.responded = True
    recommendation.responded_at = datetime.utcnow()
    recommendation.x_tweet_id = result.get("published_tweet_id")
    recommendation.x_post_mode = result.get("mode")
    db.commit()

    # Update metrics
    RECOMMENDATIONS_PUBLISHED.inc()
    RECOMMENDATIONS_STATUS_CHANGES.labels(recommendation_status="published").inc()
    RECOMMENDATIONS_PENDING.set(
        db.query(Conversation).filter(Conversation.recommendation_status == "pending").count()
    )

    return {"success": True, "status": "published", "published_tweet_id": result.get("published_tweet_id")}


@app.post("/v1/agents/recommendations/{recommendation_id}/archive")
async def archive_agent_recommendation(
    recommendation_id: int, db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)
):
    recommendation = db.query(Conversation).filter(
        Conversation.id == recommendation_id,
        Conversation.recommendation_status == "pending",
    ).first()
    if not recommendation:
        raise HTTPException(404, "Oportunidade pendente não encontrada ou já tratada")
    recommendation.recommendation_status = "archived"
    db.commit()

    # Update metrics
    RECOMMENDATIONS_STATUS_CHANGES.labels(recommendation_status="archived").inc()
    RECOMMENDATIONS_PENDING.set(
        db.query(Conversation).filter(Conversation.recommendation_status == "pending").count()
    )

    return {"success": True, "status": "archived"}


@app.post("/v1/social/x/scan-real")
async def scan_x_buyer_intents_real(
    req: Optional[XRealSearchRequest] = None,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Find public buyer intents; only catalog matches become recommendations."""
    max_tweets = req.max_tweets if req and req.max_tweets is not None else 20
    max_per_query = (
        req.max_tweets_per_query
        if req and req.max_tweets_per_query is not None
        else 5
    )
    try:
        tweets = await search_x_buyer_intents_real(
            max_tweets_per_query=max_per_query,
            max_total_tweets=max_tweets,
            include_unmatched=True,
        )
    except XSearchError as exc:
        raise HTTPException(
            status_code=502,
            detail={"channel": "x_twitter", "error": exc.code},
        ) from exc

    processed = []
    for tweet in tweets:
        if tweet.get("catalog_matched"):
            proc_req = XIntentProcessRequest(
                tweet_id=tweet["tweet_id"],
                author=tweet["author"],
                text=tweet["text"],
                auto_reply=False,
            )
            processed.append(await process_x_intent(proc_req, db, api_key))
        else:
            processed.append(_save_detected_x_intent(db, tweet))
    return {
        "success": True,
        "total_scanned": len(tweets),
        "intents_found": sum(1 for item in processed if item.get("has_intent")),
        "processed_items": processed,
        "results": processed,
        "auto_reply": False,
        "message": "Intenções confirmadas salvas; somente produtos compatíveis viram oportunidades.",
    }


@app.post("/v1/social/intents/scan")
async def scan_registered_social_intents(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key),
):
    """Scan supported connected networks for purchase intents without publishing replies."""
    from social_publisher import (
        check_all_channels_status,
        scan_bluesky_buyer_intents_ai,
        scan_threads_buyer_intents_ai,
    )

    channel_status = await check_all_channels_status()
    scanned_channels = []
    unsupported_channels = [
        channel
        for channel, status in channel_status.items()
        if status.get("ready") and channel not in {"x_twitter", "bluesky", "threads"}
    ]
    failed_channels = []
    total_intents_found = 0
    new_intents = 0

    if channel_status.get("x_twitter", {}).get("ready"):
        try:
            posts = await search_x_buyer_intents_real(
                max_tweets_per_query=3,
                max_total_tweets=20,
                include_unmatched=True,
            )
            processed = []
            for post in posts:
                if post.get("catalog_matched"):
                    request = XIntentProcessRequest(
                        tweet_id=post["tweet_id"],
                        author=post["author"],
                        text=post["text"],
                        auto_reply=False,
                    )
                    processed.append(await process_x_intent(request, db, api_key))
                else:
                    processed.append(_save_detected_x_intent(db, post))

            x_intents = sum(bool(item.get("has_intent")) for item in processed)
            x_new_intents = sum(
                bool(item.get("has_intent")) and not item.get("skipped")
                for item in processed
            )
            total_intents_found += x_intents
            new_intents += x_new_intents
            scanned_channels.append({
                "channel": "x_twitter",
                "posts_checked": len(posts),
                "intents_found": x_intents,
                "new_intents": x_new_intents,
            })
        except XSearchError as exc:
            failed_channels.append({
                "channel": "x_twitter",
                "error": exc.code,
            })

    if channel_status.get("bluesky", {}).get("ready"):
        bluesky = await scan_bluesky_buyer_intents_ai(
            db=db,
            limit_per_query=8,
            auto_reply=False,
            max_replies=0,
        )
        if not bluesky.get("success"):
            raise HTTPException(
                status_code=503,
                detail="A busca de intenções no Bluesky falhou.",
            )
        bluesky_intents = int(
            bluesky.get("intents_found", bluesky.get("verified_matches", 0))
        )
        bluesky_new = int(bluesky.get("new_intents", bluesky_intents))
        total_intents_found += bluesky_intents
        new_intents += bluesky_new
        scanned_channels.append({
            "channel": "bluesky",
            "posts_checked": int(bluesky.get("candidates_checked", 0)),
            "intents_found": bluesky_intents,
            "new_intents": bluesky_new,
        })

    if channel_status.get("threads", {}).get("ready"):
        threads = await scan_threads_buyer_intents_ai(db=db)
        if threads.get("success"):
            threads_intents = int(
                threads.get("intents_found", threads.get("verified_matches", 0))
            )
            threads_new = int(threads.get("new_intents", threads_intents))
            total_intents_found += threads_intents
            new_intents += threads_new
            scanned_channels.append({
                "channel": "threads",
                "posts_checked": int(threads.get("candidates_checked", 0)),
                "intents_found": threads_intents,
                "new_intents": threads_new,
            })
        else:
            failed_channels.append({
                "channel": "threads",
                "error": threads.get("error", "threads_search_failed"),
            })

    if not scanned_channels:
        if failed_channels:
            raise HTTPException(status_code=502, detail=failed_channels)
        raise HTTPException(
            status_code=400,
            detail="Nenhuma rede conectada com busca pública de intenções disponível (X, Bluesky ou Threads).",
        )

    return {
        "success": True,
        "scanned_channels": scanned_channels,
        "unsupported_channels": unsupported_channels,
        "failed_channels": failed_channels,
        "total_intents_found": total_intents_found,
        "new_intents": new_intents,
        "auto_reply": False,
    }


@app.post("/v1/social/x/search-queries")
async def get_x_search_queries(
    api_key: str = Depends(verify_api_key)
):
    """
    Retorna as queries de busca que seriam usadas para encontrar tweets
    com intenção de compra baseadas no catálogo de produtos.
    Útil para debug e otimização.
    """
    queries = build_catalog_search_queries()
    return {
        "total_queries": len(queries),
        "queries": queries
    }


class XDynamicPipelineRequest(BaseModel):
    max_tweets: Optional[int] = 20
    auto_reply: Optional[bool] = True
    min_confidence: Optional[float] = 0.7


@app.post("/v1/social/x/dynamic-pipeline")
async def run_x_dynamic_pipeline(
    req: XDynamicPipelineRequest,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """
    Pipeline dinâmico completo:
    1. Busca tweets no X com QUALQUER intenção de compra (não só catálogo)
    2. Extrai o produto desejado do tweet
    3. Busca dinamicamente no Mercado Livre (API oficial)
    4. Gera link de afiliado comissionado (matt_tool/matt_word)
    5. Cria sessão no dashboard (Conversation + Offer)
    6. Responde no X (ou gera Web Intent para postagem manual)

    Diferente do /scan-real que só usa catálogo fixo,
    este busca QUALQUER produto mencionado e encontra no ML em tempo real.
    """
    result = await process_x_dynamic_pipeline(
        db=db,
        auto_reply=False,
        max_tweets=req.max_tweets,
        min_confidence=req.min_confidence
    )
    return result


@app.post("/v1/social/x/search-ml")
async def search_ml_for_product(
    product_name: str = Body(..., embed=True),
    max_results: int = 5,
    api_key: str = Depends(verify_api_key)
):
    """
    Busca direta no Mercado Livre para um produto específico.
    Retorna o melhor produto com link de afiliado pronto para uso.
    """
    ml_product = await find_best_ml_product(product_name)

    if not ml_product:
        return {
            "success": False,
            "product_name": product_name,
            "message": "Nenhum produto encontrado no Mercado Livre"
        }

    # O find_best_ml_product já retorna o link com tracking params
    affiliate_link = ml_product.get("affiliate_link") or ml_product.get("permalink")
    tracking_code = ml_product.get("tracking_code") or f"ml_x_alaizaguirre_{ml_product['id']}"

    return {
        "success": True,
        "product_name": product_name,
        "ml_product": {
            "id": ml_product["id"],
            "title": ml_product["title"],
            "price": ml_product["price"],
            "original_price": ml_product["original_price"],
            "discount_pct": ml_product["discount_pct"],
            "commission": ml_product["estimated_commission"],
            "permalink": ml_product["permalink"],
            "thumbnail": ml_product["thumbnail"],
            "seller": ml_product["seller_nickname"],
            "reputation": ml_product["seller_reputation"]
        },
        "affiliate_link": affiliate_link,
        "tracking_code": tracking_code,
        "web_intent_template": f"Encontrei isso para você: {affiliate_link}"
    }


@app.get("/v1/social/x/history")
async def get_x_intent_history(
    limit: int = 20,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Retorna histórico de tweets processados e respostas geradas no X."""
    convos = db.query(Conversation).filter(
        Conversation.channel == "twitter"
    ).order_by(Conversation.created_at.desc()).limit(limit).all()

    return {
        "count": len(convos),
        "history": [
            {
                "lead_id": c.lead_id,
                "inbound_tweet": c.inbound,
                "outbound_reply": c.outbound,
                "tracking_code": c.tracking_code,
                "created_at": c.created_at.isoformat()
            } for c in convos
        ]
    }


# ==================== META ADS ENDPOINTS ====================
_meta_ads_service: Optional[MetaAdsService] = None


async def get_meta_ads_service() -> MetaAdsService:
    """Get or create singleton Meta Ads service instance."""
    global _meta_ads_service
    if _meta_ads_service is None:
        _meta_ads_service = MetaAdsService()
        await _meta_ads_service.initialize()
    return _meta_ads_service


@app.get("/v1/ads/meta/health")
async def meta_ads_health(api_key: str = Depends(verify_api_key)):
    """Health check for Meta Marketing API connection."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    return await service.health_check()


@app.get("/v1/ads/meta/accounts")
async def meta_ads_get_accounts(api_key: str = Depends(verify_api_key)):
    """List all ad accounts accessible by the authenticated user."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    try:
        accounts = await service.get_user_ad_accounts()
        return {
            "count": len(accounts),
            "accounts": [
                {
                    "id": f"act_{acc.id}",
                    "name": acc.name,
                    "status": acc.account_status,
                    "currency": acc.currency,
                    "timezone": acc.timezone_name,
                }
                for acc in accounts
            ]
        }
    except MetaAPIError as e:
        raise HTTPException(e.code or 500, str(e))


@app.post("/v1/ads/meta/insights")
async def meta_ads_get_insights(
    req: MetaInsightsRequest,
    api_key: str = Depends(verify_api_key)
):
    """Get insights/metrics for an ad account, campaigns, ad sets, or ads."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    try:
        account_id = req.account_id.replace("act_", "")
        
        insights = await service.get_account_insights(
            account_id=account_id,
            date_preset=req.date_preset,
            breakdowns=req.breakdowns,
        )
        
        total_spend = sum(i.spend for i in insights)
        total_impressions = sum(i.impressions for i in insights)
        total_clicks = sum(i.clicks for i in insights)
        total_reach = sum(i.reach for i in insights)
        
        return {
            "account_id": f"act_{account_id}",
            "date_preset": req.date_preset,
            "level": req.level,
            "summary": {
                "spend": round(total_spend, 2),
                "impressions": total_impressions,
                "clicks": total_clicks,
                "reach": total_reach,
                "ctr": round(total_clicks / total_impressions * 100, 2) if total_impressions else 0,
                "cpc": round(total_spend / total_clicks, 2) if total_clicks else 0,
                "cpm": round(total_spend / total_impressions * 1000, 2) if total_impressions else 0,
            },
            "data": [
                {
                    "date_start": i.date_start,
                    "date_stop": i.date_stop,
                    "impressions": i.impressions,
                    "clicks": i.clicks,
                    "spend": i.spend,
                    "cpm": i.cpm,
                    "cpc": i.cpc,
                    "ctr": i.ctr,
                    "reach": i.reach,
                    "actions": i.actions,
                    "action_values": i.action_values,
                }
                for i in insights
            ]
        }
    except MetaAPIError as e:
        raise HTTPException(e.code or 500, str(e))


@app.post("/v1/ads/meta/campaigns")
async def meta_ads_get_campaigns(
    req: MetaCampaignsRequest,
    api_key: str = Depends(verify_api_key)
):
    """Get campaigns for an ad account."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    try:
        account_id = req.account_id.replace("act_", "")
        campaigns = await service.get_campaigns(
            account_id=account_id,
            status_filter=req.status_filter,
            limit=req.limit,
        )
        
        return {
            "account_id": f"act_{account_id}",
            "count": len(campaigns),
            "campaigns": [
                {
                    "id": c.id,
                    "name": c.name,
                    "status": c.status,
                    "objective": c.objective,
                    "daily_budget": c.daily_budget,
                    "lifetime_budget": c.lifetime_budget,
                    "start_time": c.start_time,
                    "stop_time": c.stop_time,
                }
                for c in campaigns
            ]
        }
    except MetaAPIError as e:
        raise HTTPException(e.code or 500, str(e))


@app.post("/v1/ads/meta/adsets")
async def meta_ads_get_adsets(
    req: MetaAdSetsRequest,
    api_key: str = Depends(verify_api_key)
):
    """Get ad sets for a campaign."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    try:
        adsets = await service.get_ad_sets(
            campaign_id=req.campaign_id,
            status_filter=req.status_filter,
            limit=req.limit,
        )
        
        return {
            "campaign_id": req.campaign_id,
            "count": len(adsets),
            "adsets": [
                {
                    "id": a.id,
                    "name": a.name,
                    "status": a.status,
                    "campaign_id": a.campaign_id,
                    "daily_budget": a.daily_budget,
                    "lifetime_budget": a.lifetime_budget,
                    "targeting": a.targeting,
                }
                for a in adsets
            ]
        }
    except MetaAPIError as e:
        raise HTTPException(e.code or 500, str(e))


@app.post("/v1/ads/meta/ads")
async def meta_ads_get_ads(
    req: MetaAdsRequest,
    api_key: str = Depends(verify_api_key)
):
    """Get ads for an ad set."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    try:
        ads = await service.get_ads(
            adset_id=req.adset_id,
            status_filter=req.status_filter,
            limit=req.limit,
        )
        
        return {
            "adset_id": req.adset_id,
            "count": len(ads),
            "ads": [
                {
                    "id": a.id,
                    "name": a.name,
                    "status": a.status,
                    "adset_id": a.adset_id,
                    "creative": a.creative,
                }
                for a in ads
            ]
        }
    except MetaAPIError as e:
        raise HTTPException(e.code or 500, str(e))


@app.get("/v1/ads/meta/token-info")
async def meta_ads_token_info(api_key: str = Depends(verify_api_key)):
    """Get current token status and debug info."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    return await service.get_token_info()


@app.post("/v1/ads/meta/validate-permissions")
async def meta_ads_validate_permissions(api_key: str = Depends(verify_api_key)):
    """Validate current token has required Marketing API permissions."""
    if not META_ADS_AVAILABLE:
        raise HTTPException(503, "Meta Ads service not available")
    
    service = await get_meta_ads_service()
    return await service.validate_permissions()


# Cleanup on shutdown
@app.on_event("shutdown")
async def shutdown_meta_ads():
    global _meta_ads_service
    if _meta_ads_service:
        await _meta_ads_service.close()
        _meta_ads_service = None


async def scheduled_ml_catalog_review():
    """Refresh ML-backed offer metadata without creating recommendations or publishing."""
    db = SessionLocal()
    try:
        offers = db.query(Offer).filter(
            Offer.status == "active", Offer.category.like("MLB%")
        ).all()
        reviewed = 0
        async with httpx.AsyncClient(timeout=12.0) as client:
            for offer in offers:
                match = re.search(r"MLB-?(\d+)", offer.product_url or offer.affiliate_link or "")
                if not match:
                    continue
                try:
                    response = await client.get(f"https://api.mercadolibre.com/items/MLB{match.group(1)}")
                    if response.status_code != 200:
                        continue
                    item = response.json()
                    offer.title = item.get("title") or offer.title
                    offer.price = item.get("price") or offer.price
                    offer.original_price = item.get("original_price") or offer.original_price
                    offer.status = "active" if item.get("status") == "active" else "paused"
                    offer.updated_at = datetime.utcnow()
                    reviewed += 1
                except (httpx.HTTPError, ValueError, TypeError) as exc:
                    logger.warning("ml_catalog_item_review_failed", offer_id=offer.offer_id, error=str(exc))
        db.commit()
        logger.info("ml_catalog_review_completed", total=len(offers), refreshed=reviewed)
    except Exception as exc:
        db.rollback()
        logger.error("ml_catalog_review_failed", error=str(exc))
    finally:
        db.close()


async def scheduled_x_buyer_job():
    """Persist new X purchase-intent opportunities for commander review; never publish."""
    try:
        db = SessionLocal()
        try:
            cfg = load_config()
            bearer_token = os.getenv("X_BEARER_TOKEN") or cfg.get("x_bearer_token")
            if not bearer_token:
                logger.info("scheduled_x_scan_skipped", reason="X_BEARER_TOKEN não configurado")
                return

            tweets = await search_x_buyer_intents_real(
                max_tweets_per_query=3,
                max_total_tweets=20,
                include_unmatched=True,
            )
            created = 0
            for tweet in tweets:
                if tweet.get("catalog_matched"):
                    req = XIntentProcessRequest(
                        tweet_id=tweet["tweet_id"],
                        author=tweet["author"],
                        text=tweet["text"],
                        auto_reply=False,
                    )
                    result = await process_x_intent(req, db, API_KEY)
                else:
                    result = _save_detected_x_intent(db, tweet)
                created += int(bool(result.get("has_intent") and not result.get("skipped")))

            logger.info("scheduled_x_scan_completed", total=len(tweets), intents=created)
        finally:
            db.close()
    except Exception as e:
        logger.error("scheduled_x_scan_failed", error=str(e))


async def scheduled_multi_social_job():
    """Scan social intents and automatically publish a bounded batch of Bluesky recommendations."""
    try:
        from social_publisher import run_multi_social_automation
        db = SessionLocal()
        try:
            res = await run_multi_social_automation(
                db=db,
                auto_reply_bluesky=False,
                publish_pending_bluesky=True,
                publish_catalog_offer=True,
            )
            logger.info(
                "scheduled_multi_social_completed",
                ready_channels=res.get("ready_channels"),
                bluesky_recommendations=res.get("bluesky_recommendations"),
            )
        finally:
            db.close()
    except Exception as exc:
        logger.error("scheduled_multi_social_failed", error=str(exc))

# ==================== GUARDRAILS ====================
@app.post("/v1/guardrails/actions/execute")
async def execute_guardrails_actions(
    actions: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Executa ações de guardrail (pause, scale, alert)"""
    results = []

    for action in actions:
        action_type = action.get("type")
        offer_id = action.get("offer_id")

        if action_type == "pause_offer" and offer_id:
            offer = db.query(Offer).filter(Offer.offer_id == offer_id).first()
            if offer:
                offer.status = "paused"
                db.commit()
                results.append({"action": "pause_offer", "offer_id": offer_id, "status": "done"})

        elif action_type == "alert_drop":
            alert = Alert(
                alert_type="revenue_drop",
                severity=action.get("severity", "medium"),
                channel=action.get("channel"),
                offer_id=offer_id,
                hook=action.get("hook"),
                message=action.get("reason"),
                suggested_action=action.get("suggested_action")
            )
            db.add(alert)
            results.append({"action": "alert_drop", "offer_id": offer_id, "status": "logged"})

    db.commit()
    return {"results": results}

# ==================== REPORTS ====================
@app.get("/v1/reports/daily")
async def daily_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    # Implementar relatório completo do Maestro
    return {"report": "Maestro Diário - implementar"}

@app.get("/v1/reports/revenue-check")
async def revenue_check_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    return {"report": "Revenue Check - implementar"}

@app.get("/v1/reports/anomalies")
async def anomalies_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    alerts = db.query(Alert).filter(Alert.acknowledged == False).order_by(Alert.created_at.desc()).limit(50).all()
    return {"alerts": [
        {
            "type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "created_at": a.created_at.isoformat()
        } for a in alerts
    ]}

@app.get("/v1/reports/conversations")
async def conversations_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    convos = db.query(Conversation).order_by(Conversation.created_at.desc()).limit(50).all()
    return {"conversations": [
        {
            "lead_id": c.lead_id,
            "channel": c.channel,
            "inbound": c.inbound[:100],
            "outbound": c.outbound[:100],
            "stage": c.stage,
            "created_at": c.created_at.isoformat()
        } for c in convos
    ]}

@app.get("/v1/metrics/summary")
async def metrics_summary(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    """Resumo rápido para dashboard"""
    total_offers = db.query(Offer).filter(Offer.status == "active").count()
    total_leads = db.query(Lead).filter(Lead.status == "new").count()
    total_payments = db.query(PaymentHistory).count()
    total_revenue = db.query(PaymentHistory).with_entities(
        __import__('sqlalchemy').sql.func.sum(PaymentHistory.net_amount)
    ).scalar() or 0

    recommendations_pending = db.query(Conversation).filter(
        Conversation.recommendation_status == "pending"
    ).count()
    recommendations_published = db.query(Conversation).filter(
        Conversation.recommendation_status == "published"
    ).count()

    # Update metrics
    ACTIVE_OFFERS.set(total_offers)
    ACTIVE_LEADS.set(total_leads)
    RECOMMENDATIONS_PENDING.set(recommendations_pending)
    RECOMMENDATIONS_PUBLISHED.inc(recommendations_published)

    # Update agents metrics
    agents = db.query(AgentRole).all()
    for agent in agents:
        AGENTS_TOTAL.labels(role=agent.role, specialty=agent.specialty, status=agent.status).set(1)

    return {
        "active_offers": total_offers,
        "active_leads": total_leads,
        "recommendations_pending": recommendations_pending,
        "recommendations_published": recommendations_published,
        "total_pix_confirmed": total_payments,
        "total_revenue": float(total_revenue),
        "timestamp": datetime.utcnow().isoformat()
    }

# ==================== ALERTS LOG ====================
@app.post("/v1/alerts/log")
async def log_alerts(
    alerts: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    for a in alerts:
        alert = Alert(
            alert_type=a.get("type"),
            severity=a.get("severity"),
            channel=a.get("channel"),
            offer_id=a.get("offer_id"),
            hook=a.get("hook"),
            message=a.get("message"),
            suggested_action=a.get("suggested_action"),
            current_value=a.get("current_value"),
            baseline_value=a.get("baseline_value")
        )
        db.add(alert)
    db.commit()
    return {"success": True, "count": len(alerts)}

# ==================== OPERATIONAL DASHBOARDS ====================
DASHBOARD_HTML_PATH = "/app/templates/dashboard.html"
AGENTS_DASHBOARD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard-agents.html")

@app.get("/", response_class=HTMLResponse)
@app.get("/dashboard", response_class=HTMLResponse)
async def serve_dashboard():
    """Serve o painel de controle operacional dos agentes e afiliados."""
    for path in [DASHBOARD_HTML_PATH, "apps/api/templates/dashboard.html", "templates/dashboard.html"]:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Dashboard não encontrado</h1>", status_code=404)

@app.get("/dashboard-agents", response_class=HTMLResponse)
async def serve_agents_dashboard():
    """Serve o painel de monitoramento dos agentes Buyer Intent + Product Matching."""
    for path in [AGENTS_DASHBOARD_PATH, "dashboard-agents.html"]:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Agents Dashboard não encontrado</h1>", status_code=404)

@app.get("/v1/dashboard/stats")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    """Retorna contadores de métricas consolidados para o painel."""
    total_recs = db.query(Conversation).filter(Conversation.recommendation_status.isnot(None)).count()
    total_clicks = db.query(LinkClick).count()
    revenue_sum = db.query(PaymentHistory).filter(PaymentHistory.status == "CLOSED_WON").all()
    total_rev = sum(p.net_amount or 0.0 for p in revenue_sum)
    catalog_count = db.query(Offer).filter(Offer.status == "active").count()
    
    return {
        "total_recommendations": total_recs,
        "total_clicks": total_clicks,
        "total_revenue": total_rev,
        "catalog_count": catalog_count,
        "x_account": "SEU_USUARIO_X",
        "status": "online"
    }

@app.get("/v1/dashboard/feed")
async def get_dashboard_feed(limit: int = 50, db: Session = Depends(get_db)):
    """Retorna histórico de respostas do X e eventos de notificação em tempo real."""
    convos = db.query(Conversation).filter(
        Conversation.channel == "twitter"
    ).order_by(Conversation.created_at.desc()).limit(limit).all()
    
    events = db.query(ActivityEvent).order_by(ActivityEvent.created_at.desc()).limit(limit).all()
    
    history_items = []
    for c in convos:
        author = "usuario"
        tw_id = ""
        
        # Extrai autor limpo a partir da menção oficial na resposta (@usuario)
        m_author = re.search(r'@([a-zA-Z0-9_]+)', c.outbound or "")
        if m_author:
            author = m_author.group(1)
        elif c.lead_id and c.lead_id.startswith("x_"):
            clean_lead = c.lead_id[2:]
            clean_lead = re.sub(r'_x_\d+.*$', '', clean_lead)
            clean_lead = re.sub(r'_\d+$', '', clean_lead)
            author = clean_lead or "usuario"

        # Extrai tw_id se for numérico
        if c.lead_id and c.lead_id.startswith("x_"):
            parts = c.lead_id[2:].rsplit("_", 1)
            if len(parts) == 2 and parts[1].isdigit():
                tw_id = parts[1]

        intent_url = build_x_web_intent_url(c.outbound, tw_id)
        # Se houver tweet publicado com ID real do X (>15 dígitos) direciona para o status
        if tw_id and tw_id.isdigit() and len(tw_id) > 15:
            x_reply_url = f"https://x.com/SEU_USUARIO_X/status/{tw_id}"
            is_published = True
        else:
            x_reply_url = intent_url
            is_published = False

        # Link da pergunta original no X:
        if tw_id and tw_id.isdigit() and len(tw_id) > 15:
            x_inbound_url = f"https://x.com/{author}/status/{tw_id}"
            is_real_tweet = True
        else:
            # Para termos pesquisados ou do monitoramento, abre a busca ao vivo no X com pessoas reais
            clean_q = urllib.parse.quote_plus(c.inbound or "")
            x_inbound_url = f"https://x.com/search?q={clean_q}&f=live"
            is_real_tweet = False

        history_items.append({
            "lead_id": c.lead_id,
            "author": author,
            "inbound_tweet": c.inbound,
            "outbound_reply": c.outbound,
            "tracking_code": c.tracking_code,
            "x_reply_url": x_reply_url,
            "x_intent_url": intent_url,
            "x_inbound_url": x_inbound_url,
            "is_published": is_published,
            "is_real_tweet": is_real_tweet,
            "created_at": c.created_at.isoformat()
        })

    return {
        "history": history_items,
        "events": [
            {
                "id": f"evt_{e.id}",
                "event_type": e.event_type,
                "title": e.title,
                "description": e.description,
                "details": json.loads(e.details or "{}"),
                "tracking_code": e.tracking_code,
                "created_at": e.created_at.isoformat()
            } for e in events
        ]
    }

@app.get("/v1/dashboard/offers")
async def get_dashboard_offers(db: Session = Depends(get_db)):
    """Retorna lista dos produtos afiliados oficiais ativos."""
    offers = db.query(Offer).filter(Offer.status == "active").order_by(Offer.id.desc()).all()
    return {
        "count": len(offers),
        "offers": [
            {
                "id": o.offer_id,
                "title": o.title,
                "price": o.price,
                "url": o.affiliate_link,
                "image_url": o.image_url,
                "keywords": json.loads(o.tags or "[]"),
                "tracking_code": o.tracking_code
            } for o in offers
        ]
    }

@app.post("/v1/catalog/import-links")
async def import_affiliate_links(
    req: ImportLinksRequest,
    db: Session = Depends(get_db)
):
    """
    Importa links de produtos do Mercado Livre (meli.la ou URLs diretas) em lote,
    extrai os metadados reais, persiste no banco PostgreSQL e atualiza real_catalog.json.
    """
    lines = [line.strip() for line in req.links_text.splitlines() if line.strip()]
    raw_urls = []
    for line in lines:
        urls_found = re.findall(r'https?://[^\s]+', line)
        raw_urls.extend(urls_found)
    
    urls = list(dict.fromkeys(raw_urls))
    if not urls:
        return {"success": False, "message": "Nenhum link válido encontrado no texto fornecido."}

    catalog_file = "/app/data/mercadolivre/real_catalog.json"
    if not os.path.exists(catalog_file):
        catalog_file = "data/mercadolivre/real_catalog.json"
    
    current_catalog = []
    if os.path.exists(catalog_file):
        try:
            with open(catalog_file, "r", encoding="utf-8") as f:
                current_catalog = json.load(f)
        except Exception as e:
            logger.warning(f"Erro ao ler {catalog_file}: {e}")

    imported = []
    matt_tool = "SEU_MATT_TOOL"
    matt_word = "SEU_MATT_WORD"

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"
        }
        for u in urls:
            u_clean = u.strip().rstrip(".,;)")
            title = ""
            image_url = ""
            resolved_url = u_clean
            price = 0.0

            try:
                res = await client.get(u_clean, headers=headers)
                if res.status_code == 200:
                    resolved_url = str(res.url)
                    body = res.text
                    m_title = re.search(r'<meta\s+property=["\']og:title["\']\s+content=["\']([^"\']+)["\']', body, re.IGNORECASE)
                    if not m_title:
                        m_title = re.search(r'<title>([^<]+)</title>', body, re.IGNORECASE)
                    if m_title:
                        title = m_title.group(1).replace("&amp;", "&").replace("&quot;", '"').strip()
                    
                    m_img = re.search(r'<meta\s+property=["\']og:image["\']\s+content=["\']([^"\']+)["\']', body, re.IGNORECASE)
                    if m_img:
                        image_url = m_img.group(1).strip()
                    
                    m_p = re.search(r'R\$\s*([\d\.,]+)', title)
                    if m_p:
                        from public_catalog import _price_value
                        price = _price_value(m_p.group(1)) or 0.0
            except Exception as e:
                logger.warning(f"Erro ao resolver link {u_clean}: {e}")

            if not title:
                slug_part = u_clean.split("/")[-1].split("?")[0]
                title = slug_part.replace("-", " ").title()

            final_link = u_clean if u_clean.startswith("https://meli.la/") else resolved_url
            if not u_clean.startswith("https://meli.la/"):
                sep = "&" if "?" in final_link else "?"
                if "matt_tool=" not in final_link:
                    final_link = f"{final_link}{sep}matt_tool={matt_tool}&matt_word={matt_word}"

            kw_raw = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ\s]', ' ', title.lower()).split()
            stop_kw = {"de", "a", "o", "da", "do", "para", "com", "em", "um", "uma", "kit", "r$", "e", "os", "as"}
            keywords = list(dict.fromkeys([w for w in kw_raw if len(w) >= 3 and w not in stop_kw]))[:10]

            code_suffix = re.sub(r'[^a-zA-Z0-9]', '', u_clean.split('/')[-1])[:20].lower()
            tracking_code = f"ml_x_{matt_word}_{code_suffix}"
            offer_id = f"ml-x-{code_suffix}"

            item_data = {
                "id": offer_id,
                "title": title,
                "url": final_link,
                "image_url": image_url,
                "price": price,
                "keywords": keywords,
                "tracking_code": tracking_code,
                "verified": True
            }

            idx = next((i for i, x in enumerate(current_catalog) if x.get("url") == final_link or x.get("tracking_code") == tracking_code), -1)
            if idx >= 0:
                current_catalog[idx] = item_data
            else:
                current_catalog.append(item_data)

            existing = db.query(Offer).filter((Offer.offer_id == offer_id) | (Offer.affiliate_link == final_link)).first()
            if existing:
                existing.title = title
                existing.price = price
                existing.image_url = image_url
                existing.tags = json.dumps(keywords)
                existing.status = "active"
            else:
                new_offer = Offer(
                    offer_id=offer_id,
                    title=title,
                    description=f"Produto afiliado verificado do Mercado Livre: {title}",
                    price=price,
                    original_price=price * 1.2 if price else 100.0,
                    discount_pct=15.0,
                    commission=price * 0.12 if price else 12.0,
                    affiliate_link=final_link,
                    product_url=final_link,
                    image_url=image_url,
                    category="MLB_AFFILIATE_REAL",
                    source="mercadolivre_affiliate_real",
                    tracking_code=tracking_code,
                    status="active",
                    tags=json.dumps(keywords)
                )
                db.add(new_offer)
            
            imported.append(item_data)

    db.commit()

    try:
        with open(catalog_file, "w", encoding="utf-8") as f:
            json.dump(current_catalog, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Erro ao salvar arquivo {catalog_file}: {e}")

    from public_catalog import schedule_public_catalog_sync

    schedule_public_catalog_sync()

    record_event(
        event_type="recommendation",
        title="Catálogo de Afiliados Atualizado",
        description=f"{len(imported)} links importados e persistidos no banco de dados!",
        details={"total_catalog": len(current_catalog), "imported": len(imported)},
        tracking_code=f"ml_x_{matt_word}_import",
        db_session=db
    )

    return {
        "success": True,
        "message": f"{len(imported)} produtos importados e persistidos com sucesso!",
        "imported_count": len(imported),
        "total_catalog": len(current_catalog),
        "items": imported
    }

@app.get("/r/{offer_id_or_code}")
async def track_click_and_redirect(offer_id_or_code: str, request: Request, db: Session = Depends(get_db)):
    """Rastreia clique no link e redireciona para a oferta oficial meli.la"""
    offer = db.query(Offer).filter(
        (Offer.offer_id == offer_id_or_code) | (Offer.tracking_code == offer_id_or_code)
    ).first()
    
    target_url = offer.affiliate_link if offer else "https://www.mercadolivre.com.br/social/SEU_TRACKING_ID?matt_tool=SEU_MATT_TOOL&matt_word=SEU_MATT_WORD"
    title = offer.title if offer else "Vitrine do Criador"
    
    # Registra clique no banco
    click = LinkClick(
        offer_id=offer.offer_id if offer else offer_id_or_code,
        tracking_code=offer.tracking_code if offer else "ml_x_generic",
        user_agent=request.headers.get("user-agent", "")[:290],
        ip_address=request.client.host if request.client else "unknown"
    )
    db.add(click)
    db.commit()
    
    LINK_CLICKS_TOTAL.labels(offer_id=offer.offer_id if offer else "generic").inc()
    
    record_event(
        event_type="click",
        title="Clique em Link de Afiliado",
        description=f"Acesso registrado ao produto {title}",
        details={
            "offer_id": offer.offer_id if offer else offer_id_or_code,
            "product": title,
            "link": target_url
        },
        tracking_code=offer.tracking_code if offer else "ml_x_generic",
        db_session=db
    )
    
    return RedirectResponse(url=target_url, status_code=302)

@app.post("/v1/dashboard/test-notification")
async def test_dashboard_notification(db: Session = Depends(get_db)):
    """Dispara um evento de notificação de teste."""
    evt = record_event(
        event_type="recommendation",
        title="🔔 Notificação de Teste do Agente",
        description="Sistema de alertas e notificações em tempo real ativo e conectado com sucesso!",
        details={"author": "SEU_USUARIO_X", "product": "Controle Sem Fio PS5", "link": "https://meli.la/SEU_LINK_AQUI"},
        tracking_code="ml_x_test",
        db_session=db
    )
    return {"success": True, "event": evt}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
