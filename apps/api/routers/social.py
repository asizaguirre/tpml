"""FastAPI router for multi-social ML affiliate publishing and intent scanning."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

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

router = APIRouter(prefix="/v1/social", tags=["social"])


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
    auto_reply_bluesky: bool = True,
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
    """Generate public catalog HTML from real_catalog.json and push to GitHub Pages."""
    import base64
    import html as html_lib
    import os
    from datetime import datetime
    import httpx

    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="GITHUB_TOKEN não configurado no .env")

    products = load_full_catalog()
    cards = []
    for p in products:
        title = html_lib.escape(p.get("title", "Oferta Mercado Livre"))
        url = html_lib.escape(p.get("url", "#"))
        img = html_lib.escape(p.get("image_url") or "")
        price = p.get("price")
        price_str = f"R$ {price}" if price and not str(price).startswith("R$") else (str(price) if price else "Ver preço no ML")
        img_tag = f'<img src="{img}" alt="{title}" loading="lazy" class="w-full h-48 object-contain bg-white rounded-lg p-2">' if img else ""
        cards.append(
            f'<article class="bg-white rounded-xl shadow-sm border border-slate-200 p-4 flex flex-col justify-between">'
            f'<div>{img_tag}<h2 class="text-sm font-semibold text-slate-800 mt-3">{title}</h2></div>'
            f'<div class="mt-4"><p class="text-lg font-bold text-emerald-600">{html_lib.escape(price_str)}</p>'
            f'<a href="{url}" target="_blank" rel="noopener noreferrer" class="mt-2 block text-center bg-amber-400 hover:bg-amber-500 text-slate-900 font-semibold py-2 px-3 rounded-lg text-sm">Ver Oferta no Mercado Livre</a></div></article>'
        )

    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    index_html = (
        f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Achou Levou Ofertas — Catálogo Afiliado Mercado Livre</title><script src="https://cdn.tailwindcss.com"></script></head>'
        f'<body class="bg-slate-50 text-slate-900 min-h-screen flex flex-col">'
        f'<header class="bg-slate-900 text-white py-6 px-4"><div class="max-w-6xl mx-auto flex flex-wrap items-center justify-between gap-4">'
        f'<div><h1 class="text-2xl font-bold">Achou Levou Ofertas</h1><p class="text-sm text-slate-300">Ofertas verificadas no Mercado Livre ({len(products)} produtos)</p></div>'
        f'<div class="text-xs text-slate-300 flex gap-4"><a href="termos-de-servico.html" class="underline">Termos de Serviço</a>'
        f'<a href="politica-de-privacidade.html" class="underline">Política de Privacidade</a></div></div></header>'
        f'<main class="max-w-6xl mx-auto px-4 py-8 flex-1 w-full"><p class="text-xs text-slate-500 mb-4">Atualizado em: {now_str} | Afiliado: <code>ala_izaguirre</code></p>'
        f'<div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-5">{"".join(cards)}</div></main></body></html>'
    )

    repo = "asizaguirre/achoulevou-legal"
    api_url = f"https://api.github.com/repos/{repo}/contents/index.html"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "achoulevou-sync"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        cur = await client.get(api_url, headers=headers)
        sha = cur.json().get("sha") if cur.status_code == 200 else None
        payload = {
            "message": f"Sync {len(products)} ML products ({now_str})",
            "content": base64.b64encode(index_html.encode("utf-8")).decode("ascii"),
            "branch": "main",
        }
        if sha:
            payload["sha"] = sha
        res = await client.put(api_url, json=payload, headers=headers)
        if res.status_code not in (200, 201):
            raise HTTPException(status_code=res.status_code, detail=res.text)

    return {"success": True, "products_published": len(products), "url": "https://asizaguirre.github.io/achoulevou-legal/"}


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

    now = datetime.utcnow()
    today_start = datetime(now.year, now.month, now.day)

    intents_today = db.query(Conversation).filter(Conversation.created_at >= today_start).count()
    replies_today = db.query(Conversation).filter(
        Conversation.created_at >= today_start,
        Conversation.responded.is_(True),
    ).count()
    total_intents = db.query(Conversation).count()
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
