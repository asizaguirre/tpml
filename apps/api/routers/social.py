"""FastAPI router for multi-social ML affiliate publishing and intent scanning."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from local_llm import get_ollama_status
from social_publisher import (
    check_all_channels_status,
    load_full_catalog,
    publish_offer_to_channels,
    run_multi_social_automation,
    scan_bluesky_buyer_intents,
)
from public_catalog import sync_public_catalog

router = APIRouter(prefix="/v1/social", tags=["social"])
BRAZIL_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _local_day_start_utc_naive(now_utc: datetime) -> datetime:
    local_midnight = now_utc.astimezone(BRAZIL_TIMEZONE).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    return local_midnight.astimezone(timezone.utc).replace(tzinfo=None)


def _get_db_session():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class PublishOfferRequest(BaseModel):
    product_id: Optional[str] = None
    channels: Optional[List[str]] = None
    limit: int = 1


class BlueskyScanRequest(BaseModel):
    queries: Optional[List[str]] = None
    limit_per_query: int = 10
    auto_reply: bool = False


@router.get("/status")
async def get_social_status():
    """Return configuration and live auth status for every social network."""
    channels = await check_all_channels_status()
    catalog = load_full_catalog()
    return {
        "catalog_count": len(catalog),
        "channels": channels,
    }


@router.get("/catalog")
async def get_social_catalog(limit: int = 50):
    """Return verified Mercado Livre affiliate products eligible for social posting."""
    catalog = load_full_catalog()
    return {
        "total": len(catalog),
        "items": catalog[:limit],
    }


@router.post("/publish-offer")
async def publish_offer(req: PublishOfferRequest):
    """Publish one or more catalog products across configured social networks."""
    catalog = load_full_catalog()
    if not catalog:
        raise HTTPException(status_code=404, detail="Nenhum produto ativo encontrado no catálogo")

    if req.product_id:
        selected = [p for p in catalog if p.get("id") == req.product_id]
        if not selected:
            raise HTTPException(status_code=404, detail=f"Produto {req.product_id} não encontrado")
    else:
        selected = catalog[: max(1, min(req.limit, 10))]

    deliveries = []
    for product in selected:
        deliveries.append(await publish_offer_to_channels(product, req.channels))

    return {"published_count": len(deliveries), "deliveries": deliveries}


@router.post("/bluesky/scan")
async def bluesky_scan(req: BlueskyScanRequest):
    """Scan Bluesky for Portuguese buyer-intent posts and optionally reply with ML affiliate links."""
    return scan_bluesky_buyer_intents(
        queries=req.queries,
        limit_per_query=req.limit_per_query,
        auto_reply=req.auto_reply,
    )


@router.get("/ai-status")
async def ai_status():
    """Return local Ollama availability and loaded models."""
    return await get_ollama_status()


@router.post("/automation/run")
async def run_automation(
    auto_reply_bluesky: bool = False,
    publish_catalog_offer: bool = True,
    db=Depends(_get_db_session),
):
    """Execute full multi-social automation cycle with local Ollama AI and ML catalog sync."""
    return await run_multi_social_automation(
        db=db,
        auto_reply_bluesky=auto_reply_bluesky,
        publish_catalog_offer=publish_catalog_offer,
    )


@router.post("/github-pages/sync")
async def sync_github_pages_catalog():
    """Generate the public catalog HTML and push it to GitHub Pages."""
    import httpx

    try:
        return await sync_public_catalog()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"GitHub Pages sync failed with HTTP {exc.response.status_code}",
        ) from exc


@router.get("/tiktok/auth-url")
async def get_tiktok_auth_url():
    """Return TikTok OAuth v2 URL for Content Posting API."""
    import os
    import urllib.parse
    client_key = os.getenv("TIKTOK_APP_ID", "")
    redirect_uri = os.getenv("TIKTOK_REDIRECT_URI", "http://localhost:8000/v1/social/tiktok/callback")
    params = urllib.parse.urlencode({
        "client_key": client_key,
        "scope": "user.info.basic,video.publish",
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": "achoulevou_tiktok",
    })
    return {"auth_url": f"https://www.tiktok.com/v2/auth/authorize/?{params}", "redirect_uri": redirect_uri}


@router.get("/tiktok/callback")
async def tiktok_oauth_callback(code: str = "", error: str = ""):
    """Exchange TikTok OAuth code for access token."""
    import os
    import httpx
    if error or not code:
        return {"success": False, "error": error or "missing_code"}
    client_key = os.getenv("TIKTOK_APP_ID", "")
    client_secret = os.getenv("TIKTOK_APP_SECRET", "")
    redirect_uri = os.getenv("TIKTOK_REDIRECT_URI", "http://localhost:8000/v1/social/tiktok/callback")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            "https://open.tiktokapis.com/v2/oauth/token/",
            data={
                "client_key": client_key,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        data = r.json()
        if data.get("access_token"):
            os.environ["TIKTOK_ACCESS_TOKEN"] = data["access_token"]
        return data


@router.get("/dashboard-summary")
async def get_social_dashboard_summary(db=Depends(_get_db_session)):
    """Unified summary for /dashboard-agents: today's intents/replies, profitability, schedule, channels, and publication links."""
    from main import AGENT_SETTINGS, Conversation, LinkClick, Offer, PaymentHistory, scheduler

    now_utc = datetime.now(timezone.utc)
    now_utc_naive = now_utc.replace(tzinfo=None)
    today_start = _local_day_start_utc_naive(now_utc)
    last_7_days_start = now_utc_naive - timedelta(days=7)

    intent_records = db.query(Conversation).filter(Conversation.recommendation_status.isnot(None))
    intents_today = intent_records.filter(Conversation.created_at >= today_start).count()
    intents_last_7_days = intent_records.filter(
        Conversation.created_at >= last_7_days_start
    ).count()
    replies_today = db.query(Conversation).filter(
        Conversation.created_at >= today_start,
        Conversation.responded.is_(True),
    ).count()
    total_intents = intent_records.count()
    total_published = db.query(Conversation).filter(Conversation.responded.is_(True)).count()
    pending_recs = db.query(Conversation).filter(Conversation.recommendation_status == "pending").count()

    active_offers = db.query(Offer).filter(Offer.status == "active").all()
    catalog_count = len(active_offers)
    avg_commission = (
        sum((o.commission or (o.price or 0.0) * 0.12) for o in active_offers) / catalog_count
        if catalog_count > 0
        else 12.0
    )

    # Expected profitability: ~8% conversion on published recommendations + ~3% on pending
    expected_revenue = round((total_published * 0.08 + pending_recs * 0.03) * max(avg_commission, 5.0), 2)
    real_payments = db.query(PaymentHistory).filter(PaymentHistory.status == "CLOSED_WON").all()
    real_revenue = round(sum(p.net_amount or 0.0 for p in real_payments), 2)

    clicks_today = db.query(LinkClick).filter(LinkClick.created_at >= today_start).count()
    total_clicks = db.query(LinkClick).count()

    recent_convos = (
        db.query(Conversation)
        .filter(Conversation.recommendation_status.in_(("pending", "published", "archived")))
        .order_by(Conversation.created_at.desc())
        .limit(20)
        .all()
    )
    recent_publications = [
        {
            "id": c.id,
            "channel": c.channel or "social",
            "author": c.author or "usuario",
            "product": c.match_title or c.intent_product or "Oferta ML",
            "affiliate_link": c.affiliate_link or "",
            "publication_url": c.response_url or "",
            "status": "publicada" if c.responded else (c.recommendation_status or "pendente"),
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in recent_convos
    ]

    next_run_iso = None
    if scheduler.running:
        job = scheduler.get_job("multi_social_job") or scheduler.get_job("x_buyer_job")
        if job and job.next_run_time:
            next_run_iso = job.next_run_time.isoformat()

    channels = await check_all_channels_status()
    ollama = await get_ollama_status()

    return {
        "timestamp": now_utc.isoformat(),
        "today": {
            "intents": intents_today,
            "replies": replies_today,
            "clicks": clicks_today,
        },
        "totals": {
            "intents": total_intents,
            "published": total_published,
            "pending": pending_recs,
            "clicks": total_clicks,
            "intents_last_7_days": intents_last_7_days,
            "catalog_count": catalog_count,
        },
        "profitability": {
            "expected_revenue": expected_revenue,
            "real_revenue": real_revenue,
            "avg_commission": round(avg_commission, 2),
        },
        "schedule": {
            "interval_minutes": AGENT_SETTINGS.get("scan_interval_minutes", 15),
            "scheduler_running": bool(scheduler.running),
            "next_run_iso": next_run_iso,
        },
        "ollama": ollama,
        "channels": channels,
        "recent_publications": recent_publications,
    }
