"""
Multi-Social Mercado Livre Affiliate Publisher & Buyer-Intent Monitor.

Supports:
- Meta (Facebook Page & Instagram Business via Graph API v19.0)
- Threads (Meta Threads API v1.0)
- Telegram (Bot API sendPhoto / sendMessage with inline CTA)
- Bluesky (ATProto free search + reply + post)
- TikTok (Content Posting API v2)
- WhatsApp / Messaging Webhook

Reads products directly from data/mercadolivre/real_catalog.json and
data/mercadolivre/offers/active_offers.json so newly added catalog items
are immediately available to offer across all configured networks.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("social_publisher")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.getenv("ML_DATA_DIR", str(BASE_DIR / "data" / "mercadolivre")))
if not DATA_DIR.exists() and Path("/app/data/mercadolivre").exists():
    DATA_DIR = Path("/app/data/mercadolivre")

REAL_CATALOG_PATH = DATA_DIR / "real_catalog.json"
ACTIVE_OFFERS_PATH = DATA_DIR / "offers" / "active_offers.json"
AFFILIATE_CONFIG_PATH = DATA_DIR / "affiliate_config.json"

GRAPH_API_BASE = "https://graph.facebook.com/v19.0"
THREADS_API_BASE = "https://graph.threads.net/v1.0"


def _is_placeholder(val: Optional[str]) -> bool:
    if not val:
        return True
    v = val.strip().lower()
    return (
        not v
        or v.startswith("your_")
        or v.startswith("your-")
        or v.startswith("sua-")
        or "your_" in v
        or "seu_" in v
        or "sua-api-mensageria" in v
    )


def load_affiliate_settings() -> Dict[str, str]:
    """Load ML affiliate tracking parameters from env or affiliate_config.json."""
    cfg: Dict[str, Any] = {}
    if AFFILIATE_CONFIG_PATH.exists():
        try:
            cfg = json.loads(AFFILIATE_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    return {
        "tracking_id": os.getenv("ML_TRACKING_ID") or cfg.get("tracking_id", "ala_izaguirre"),
        "matt_tool": os.getenv("ML_MATT_TOOL") or cfg.get("matt_tool", "88001558"),
        "matt_word": os.getenv("ML_MATT_WORD") or cfg.get("matt_word", "alaizaguirre"),
        "storefront_url": os.getenv("ML_STOREFRONT_URL") or cfg.get("storefront_url", ""),
    }


def ensure_affiliate_url(url: str) -> str:
    """Ensure a Mercado Livre URL carries matt_tool & matt_word affiliate params."""
    if not url:
        return load_affiliate_settings().get("storefront_url", "")
    aff = load_affiliate_settings()
    if "matt_tool=" in url or "mercadolivre.com/sec/" in url or "mercadolivre.com.br/social/" in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}matt_tool={aff['matt_tool']}&matt_word={aff['matt_word']}"


def load_full_catalog() -> List[Dict[str, Any]]:
    """Load all verified products from real_catalog.json and active_offers.json."""
    items: List[Dict[str, Any]] = []
    seen_ids = set()

    if REAL_CATALOG_PATH.exists():
        try:
            raw = json.loads(REAL_CATALOG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for item in raw:
                    if not isinstance(item, dict):
                        continue
                    title = (item.get("title") or "").strip()
                    url = (item.get("url") or "").strip()
                    if not title or not url or title.lower().startswith("minhas listas"):
                        continue
                    if item.get("verified", True) and item.get("status", "active") == "active":
                        item_id = str(item.get("id") or title[:40])
                        seen_ids.add(item_id)
                        items.append({
                            "id": item_id,
                            "title": title,
                            "url": ensure_affiliate_url(url),
                            "image_url": item.get("image_url") or "",
                            "price": item.get("price") or "",
                            "created_at": item.get("created_at") or "",
                            "keywords": item.get("keywords") or [],
                            "tracking_code": item.get("tracking_code") or "",
                            "source": "real_catalog",
                        })
        except Exception as exc:
            logger.warning("Failed reading real_catalog.json: %s", exc)

    if ACTIVE_OFFERS_PATH.exists():
        try:
            raw = json.loads(ACTIVE_OFFERS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for offer in raw:
                    if not isinstance(offer, dict) or offer.get("status") != "active":
                        continue
                    oid = str(offer.get("offer_id") or "")
                    if oid in seen_ids:
                        continue
                    items.append({
                        "id": oid,
                        "title": offer.get("title") or "Oferta Mercado Livre",
                        "url": ensure_affiliate_url(offer.get("affiliate_link") or offer.get("url") or ""),
                        "image_url": offer.get("image_url") or "",
                        "price": f"R$ {offer['price']:.2f}" if isinstance(offer.get("price"), (int, float)) else "",
                        "created_at": offer.get("created_at") or "",
                        "keywords": offer.get("tags") or [],
                        "tracking_code": offer.get("tracking_code") or "",
                        "source": "active_offers",
                    })
        except Exception as exc:
            logger.warning("Failed reading active_offers.json: %s", exc)

    return items


def format_offer_copy(product: Dict[str, Any], channel: str) -> str:
    """Format an affiliate offer message tailored to the target social network."""
    title = product.get("title", "Oferta Mercado Livre")
    price = product.get("price") or ""
    url = product.get("url", "")
    price_line = f"💰 {price}\n" if price else ""

    if channel == "telegram":
        return (
            f"🔥 <b>ACHADO NO MERCADO LIVRE</b>\n\n"
            f"📦 <b>{title}</b>\n"
            f"{price_line}"
            f"✅ Compra segura direto no Mercado Livre\n\n"
            f"👉 <a href=\"{url}\">Ver oferta agora</a>"
        )
    if channel in ("bluesky", "threads"):
        short_title = title[:160] + ("..." if len(title) > 160 else "")
        text = f"🔥 Achado no Mercado Livre:\n{short_title}\n"
        if price:
            text += f"💰 {price}\n"
        text += f"👉 {url}\n#Oferta #MercadoLivre"
        return text[:300]
    if channel == "instagram":
        return (
            f"🔥 ACHADO NO MERCADO LIVRE!\n\n"
            f"📦 {title}\n"
            f"{price_line}\n"
            f"🔗 Link na bio ou comente QUERO que te envio!\n"
            f"Referência: {url}\n\n"
            f"#mercadolivre #ofertas #achadinhos #promocao #desconto"
        )
    # facebook / whatsapp / generic
    return (
        f"🔥 Oferta selecionada no Mercado Livre!\n\n"
        f"📦 {title}\n"
        f"{price_line}"
        f"🛒 Garanta o seu com entrega rápida:\n{url}\n\n"
        f"#MercadoLivre #Ofertas #Promocao"
    )


PT_STOPWORDS = {
    "para", "com", "uma", "uns", "umas", "que", "por", "dos", "das", "nos", "nas",
    "onde", "quero", "queria", "comprar", "compro", "alguem", "alguém", "indica",
    "recomenda", "preciso", "precisando", "aqui", "isso", "esse", "essa", "este",
    "esta", "como", "mais", "muito", "voce", "você", "sobre", "tudo", "todo", "toda",
    "bom", "boa", "barato", "barata", "melhor", "preco", "preço", "link", "loja",
    "site", "mercado", "livre", "hoje", "agora", "favor", "pelo", "pela", "entre",
    "sem", "ter", "fazer", "pode", "posso", "acha", "acho", "encontro", "consigo",
    "vende", "vale", "pena", "galera", "gente", "ajuda", "minha", "meu", "seus",
}


def match_catalog_product(query_text: str, catalog: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """Find best matching product from the full catalog using non-stopword whole-word overlap."""
    items = catalog if catalog is not None else load_full_catalog()
    if not items or not query_text:
        return None

    raw_tokens = re.findall(r"[a-z0-9áéíóúãõâêôç]+", query_text.lower())
    tokens = {t for t in raw_tokens if len(t) >= 4 and t not in PT_STOPWORDS}
    if not tokens:
        return None

    best_item = None
    best_score = 0
    for item in items:
        haystack_words = set(
            re.findall(
                r"[a-z0-9áéíóúãõâêôç]+",
                " ".join([item.get("title", ""), " ".join(item.get("keywords") or [])]).lower(),
            )
        ) - PT_STOPWORDS
        score = len(tokens & haystack_words)
        if score > best_score:
            best_score = score
            best_item = item

    return best_item if best_score >= 1 else None


async def check_all_channels_status() -> Dict[str, Any]:
    """Check configuration and live authentication status for all social networks."""
    status: Dict[str, Any] = {}

    # 1. Meta (Facebook Page & Instagram Business)
    meta_user_token = os.getenv("META_ACCESS_TOKEN", "")
    meta_page_token = os.getenv("META_PAGE_ACCESS_TOKEN", "")
    meta_page_id = os.getenv("META_PAGE_ID", "")
    ig_user_id = os.getenv("IG_USER_ID", "")

    fb_info: Dict[str, Any] = {
        "configured": not _is_placeholder(meta_user_token),
        "page_id_set": not _is_placeholder(meta_page_id),
        "ready": False,
        "missing_auth": [],
    }
    ig_info: Dict[str, Any] = {
        "configured": not _is_placeholder(ig_user_id) and not _is_placeholder(meta_page_token),
        "ig_user_id_set": not _is_placeholder(ig_user_id),
        "ready": False,
        "missing_auth": [],
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        if not _is_placeholder(meta_user_token):
            try:
                r = await client.get(
                    f"{GRAPH_API_BASE}/me/permissions",
                    params={"access_token": meta_user_token},
                )
                perms_data = r.json().get("data", [])
                granted = {p["permission"] for p in perms_data if p.get("status") == "granted"}
                fb_info["granted_permissions"] = sorted(granted)
                if "pages_manage_posts" not in granted:
                    fb_info["missing_auth"].append("Permissão 'pages_manage_posts' no META_ACCESS_TOKEN")
                if "instagram_content_publish" not in granted:
                    ig_info["missing_auth"].append("Permissão 'instagram_content_publish' e 'instagram_basic'")

                acct = await client.get(
                    f"{GRAPH_API_BASE}/me/accounts",
                    params={"access_token": meta_user_token, "fields": "id,name,instagram_business_account"},
                )
                pages = acct.json().get("data", [])
                fb_info["pages_found"] = len(pages)
                if not pages and not fb_info["page_id_set"]:
                    fb_info["missing_auth"].append("Vincular/selecionar Página do Facebook no token (me/accounts vazio)")
            except Exception as exc:
                fb_info["error"] = str(exc)
        else:
            fb_info["missing_auth"].append("META_ACCESS_TOKEN")

        if _is_placeholder(meta_page_token):
            fb_info["missing_auth"].append("META_PAGE_ACCESS_TOKEN")
        else:
            try:
                pr = await client.get(f"{GRAPH_API_BASE}/me", params={"access_token": meta_page_token})
                pdata = pr.json()
                if "error" in pdata:
                    fb_info["page_token_error"] = pdata["error"].get("message")
                    fb_info["missing_auth"].append("Renovar META_PAGE_ACCESS_TOKEN (expirado)")
                else:
                    fb_info["page_name"] = pdata.get("name")
                    fb_info["ready"] = len(fb_info["missing_auth"]) == 0
            except Exception as exc:
                fb_info["page_token_error"] = str(exc)

        if not ig_info["ig_user_id_set"]:
            ig_info["missing_auth"].append("IG_USER_ID (conta Instagram Business vinculada à Página)")
        ig_info["ready"] = len(ig_info["missing_auth"]) == 0 and fb_info.get("ready", False)

    status["facebook_page"] = fb_info
    status["instagram_business"] = ig_info

    # 2. Threads
    threads_uid = os.getenv("THREADS_USER_ID", "")
    threads_tok = os.getenv("THREADS_ACCESS_TOKEN", "")
    status["threads"] = {
        "configured": not _is_placeholder(threads_uid) and not _is_placeholder(threads_tok),
        "ready": not _is_placeholder(threads_uid) and not _is_placeholder(threads_tok),
        "missing_auth": (
            ([] if not _is_placeholder(threads_uid) else ["THREADS_USER_ID"])
            + ([] if not _is_placeholder(threads_tok) else ["THREADS_ACCESS_TOKEN"])
        ),
    }

    # 3. Telegram
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "")
    tg_info: Dict[str, Any] = {
        "configured": not _is_placeholder(tg_token) and not _is_placeholder(tg_chat),
        "ready": False,
        "missing_auth": [],
    }
    if _is_placeholder(tg_token):
        tg_info["missing_auth"].append("TELEGRAM_BOT_TOKEN (via @BotFather)")
    if _is_placeholder(tg_chat):
        tg_info["missing_auth"].append("TELEGRAM_CHAT_ID (ID do canal/grupo, ex: @meu_canal)")
    if tg_info["configured"]:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(f"https://api.telegram.org/bot{tg_token}/getMe")
                data = r.json()
                if data.get("ok"):
                    tg_info["bot_username"] = data["result"].get("username")
                    tg_info["ready"] = True
                else:
                    tg_info["missing_auth"].append("TELEGRAM_BOT_TOKEN inválido")
        except Exception as exc:
            tg_info["error"] = str(exc)
    status["telegram"] = tg_info

    # 4. Bluesky
    bsky_handle = os.getenv("BSKY_HANDLE", "")
    bsky_pass = os.getenv("BSKY_APP_PASSWORD", "")
    bsky_info: Dict[str, Any] = {
        "configured": not _is_placeholder(bsky_handle) and not _is_placeholder(bsky_pass),
        "ready": False,
        "missing_auth": [],
    }
    if _is_placeholder(bsky_handle):
        bsky_info["missing_auth"].append("BSKY_HANDLE (ex: suaconta.bsky.social)")
    if _is_placeholder(bsky_pass):
        bsky_info["missing_auth"].append("BSKY_APP_PASSWORD (App Password em Configurações > Privacidade)")
    if bsky_info["configured"]:
        try:
            from atproto import Client
            c = Client()
            c.login(bsky_handle, bsky_pass)
            bsky_info["ready"] = True
            bsky_info["handle"] = bsky_handle
        except Exception as exc:
            bsky_info["validation_error"] = type(exc).__name__
            logger.warning("Bluesky auth validation failed (%s)", type(exc).__name__)
    status["bluesky"] = bsky_info

    # 5. TikTok
    tt_token = os.getenv("TIKTOK_ACCESS_TOKEN", "")
    tt_app = os.getenv("TIKTOK_APP_ID", "")
    status["tiktok"] = {
        "configured": not _is_placeholder(tt_token),
        "ready": not _is_placeholder(tt_token),
        "missing_auth": (
            ([] if not _is_placeholder(tt_app) else ["TIKTOK_APP_ID & TIKTOK_APP_SECRET"])
            + ([] if not _is_placeholder(tt_token) else ["TIKTOK_ACCESS_TOKEN (OAuth video.publish)"])
        ),
    }

    # 6. WhatsApp / Messaging
    msg_url = os.getenv("MESSAGING_WEBHOOK_URL", "")
    msg_key = os.getenv("MESSAGING_API_KEY", "")
    status["whatsapp_messaging"] = {
        "configured": not _is_placeholder(msg_url) and not _is_placeholder(msg_key),
        "ready": not _is_placeholder(msg_url) and not _is_placeholder(msg_key),
        "missing_auth": (
            ([] if not _is_placeholder(msg_url) else ["MESSAGING_WEBHOOK_URL (WhatsApp Cloud API / Evolution API)"])
            + ([] if not _is_placeholder(msg_key) else ["MESSAGING_API_KEY"])
        ),
    }

    # 7. X (Twitter)
    x_token = os.getenv("X_OAUTH2_USER_TOKEN", "")
    x_bearer_token = os.getenv("X_BEARER_TOKEN", "")
    status["x_twitter"] = {
        "configured": not _is_placeholder(x_token) or not _is_placeholder(x_bearer_token),
        "ready": not _is_placeholder(x_token) or not _is_placeholder(x_bearer_token),
    }

    return status


async def publish_to_telegram(product: Dict[str, Any]) -> Dict[str, Any]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if _is_placeholder(token) or _is_placeholder(chat_id):
        return {"channel": "telegram", "success": False, "error": "missing_auth"}

    text = format_offer_copy(product, "telegram")
    url = product.get("url", "")
    reply_markup = {
        "inline_keyboard": [[{"text": "🛒 Ver Oferta no Mercado Livre", "url": url}]]
    }
    image_url = product.get("image_url") or ""

    async with httpx.AsyncClient(timeout=15.0) as client:
        if image_url.startswith("http"):
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendPhoto",
                json={
                    "chat_id": chat_id,
                    "photo": image_url,
                    "caption": text,
                    "parse_mode": "HTML",
                    "reply_markup": reply_markup,
                },
            )
        else:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "reply_markup": reply_markup,
                },
            )
        data = resp.json()
        return {
            "channel": "telegram",
            "success": bool(data.get("ok")),
            "response": data,
        }


async def publish_to_facebook(product: Dict[str, Any]) -> Dict[str, Any]:
    page_id = os.getenv("META_PAGE_ID", "") or "me"
    token = os.getenv("META_PAGE_ACCESS_TOKEN", "")
    if _is_placeholder(token):
        return {"channel": "facebook_page", "success": False, "error": "missing_or_expired_page_token"}

    message = format_offer_copy(product, "facebook")
    payload = {
        "message": message,
        "link": product.get("url", ""),
        "access_token": token,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(f"{GRAPH_API_BASE}/{page_id}/feed", data=payload)
        data = resp.json()
        return {
            "channel": "facebook_page",
            "success": "id" in data,
            "post_id": data.get("id"),
            "response": data,
        }


async def publish_to_instagram(product: Dict[str, Any]) -> Dict[str, Any]:
    ig_user_id = os.getenv("IG_USER_ID", "")
    token = os.getenv("META_PAGE_ACCESS_TOKEN", "") or os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
    image_url = product.get("image_url", "")
    if _is_placeholder(ig_user_id) or _is_placeholder(token):
        return {"channel": "instagram_business", "success": False, "error": "missing_auth"}
    if not image_url.startswith("http"):
        return {"channel": "instagram_business", "success": False, "error": "product_missing_image_url"}

    caption = format_offer_copy(product, "instagram")
    async with httpx.AsyncClient(timeout=30.0) as client:
        c_resp = await client.post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            data={"image_url": image_url, "caption": caption, "access_token": token},
        )
        c_data = c_resp.json()
        creation_id = c_data.get("id")
        if not creation_id:
            return {"channel": "instagram_business", "success": False, "step": "create_container", "response": c_data}

        p_resp = await client.post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
        )
        p_data = p_resp.json()
        return {
            "channel": "instagram_business",
            "success": "id" in p_data,
            "media_id": p_data.get("id"),
            "response": p_data,
        }


async def publish_to_threads(product: Dict[str, Any]) -> Dict[str, Any]:
    uid = os.getenv("THREADS_USER_ID", "")
    token = os.getenv("THREADS_ACCESS_TOKEN", "")
    if _is_placeholder(uid) or _is_placeholder(token):
        return {"channel": "threads", "success": False, "error": "missing_auth"}

    text = format_offer_copy(product, "threads")
    async with httpx.AsyncClient(timeout=20.0) as client:
        c_resp = await client.post(
            f"{THREADS_API_BASE}/{uid}/threads",
            data={"media_type": "TEXT", "text": text, "access_token": token},
        )
        c_data = c_resp.json()
        creation_id = c_data.get("id")
        if not creation_id:
            return {"channel": "threads", "success": False, "response": c_data}
        p_resp = await client.post(
            f"{THREADS_API_BASE}/{uid}/threads_publish",
            data={"creation_id": creation_id, "access_token": token},
        )
        p_data = p_resp.json()
        return {"channel": "threads", "success": "id" in p_data, "post_id": p_data.get("id"), "response": p_data}


def publish_to_bluesky(product: Dict[str, Any]) -> Dict[str, Any]:
    handle = os.getenv("BSKY_HANDLE", "")
    password = os.getenv("BSKY_APP_PASSWORD", "")
    if _is_placeholder(handle) or _is_placeholder(password):
        return {"channel": "bluesky", "success": False, "error": "missing_auth"}

    from atproto import Client
    client = Client()
    client.login(handle, password)
    text = format_offer_copy(product, "bluesky")
    res = client.send_post(text=text)
    return {"channel": "bluesky", "success": True, "uri": getattr(res, "uri", None)}


async def publish_to_whatsapp(product: Dict[str, Any]) -> Dict[str, Any]:
    url = os.getenv("MESSAGING_WEBHOOK_URL", "")
    key = os.getenv("MESSAGING_API_KEY", "")
    if _is_placeholder(url) or _is_placeholder(key):
        return {"channel": "whatsapp_messaging", "success": False, "error": "missing_auth"}

    payload = {
        "channel": "whatsapp",
        "message": format_offer_copy(product, "whatsapp"),
        "product": product,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        return {"channel": "whatsapp_messaging", "success": resp.status_code < 300, "status_code": resp.status_code}


async def publish_offer_to_channels(
    product: Dict[str, Any],
    channels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Publish a catalog product across requested (or all configured) social channels."""
    target_channels = channels or ["telegram", "facebook", "instagram", "threads", "bluesky", "whatsapp"]
    results: List[Dict[str, Any]] = []

    for ch in target_channels:
        c = ch.lower().strip()
        if c == "telegram":
            results.append(await publish_to_telegram(product))
        elif c in ("facebook", "facebook_page"):
            results.append(await publish_to_facebook(product))
        elif c in ("instagram", "instagram_business"):
            results.append(await publish_to_instagram(product))
        elif c == "threads":
            results.append(await publish_to_threads(product))
        elif c == "bluesky":
            results.append(publish_to_bluesky(product))
        elif c in ("whatsapp", "whatsapp_messaging"):
            results.append(await publish_to_whatsapp(product))

    return {
        "product_id": product.get("id"),
        "product_title": product.get("title"),
        "affiliate_url": product.get("url"),
        "results": results,
    }


def scan_bluesky_buyer_intents(
    queries: Optional[List[str]] = None,
    limit_per_query: int = 10,
    auto_reply: bool = False,
) -> Dict[str, Any]:
    """Search Bluesky for Portuguese buyer-intent posts and match against real_catalog.json."""
    handle = os.getenv("BSKY_HANDLE", "")
    password = os.getenv("BSKY_APP_PASSWORD", "")
    if _is_placeholder(handle) or _is_placeholder(password):
        return {"success": False, "error": "missing_auth", "missing_auth": ["BSKY_HANDLE", "BSKY_APP_PASSWORD"]}

    from atproto import Client, models
    client = Client()
    client.login(handle, password)

    catalog = load_full_catalog()
    search_queries = queries or [
        "onde comprar",
        "quero comprar",
        "alguém indica",
        "preciso comprar",
        "recomendação de compra",
    ]

    matches: List[Dict[str, Any]] = []
    seen_uris = set()

    for q in search_queries:
        res = client.app.bsky.feed.search_posts(params={"q": q, "lang": "pt", "limit": limit_per_query})
        for post in getattr(res, "posts", []) or []:
            uri = getattr(post, "uri", "")
            if uri in seen_uris:
                continue
            seen_uris.add(uri)
            record = getattr(post, "record", None)
            text = getattr(record, "text", "") if record else ""
            author = getattr(getattr(post, "author", None), "handle", "unknown")
            matched = match_catalog_product(text, catalog)
            if not matched:
                continue

            entry: Dict[str, Any] = {
                "author": author,
                "uri": uri,
                "text": text,
                "matched_product": matched["title"],
                "affiliate_url": matched["url"],
                "replied": False,
            }
            if auto_reply:
                reply_text = (
                    f"Oi @{author}! Achei essa opção no Mercado Livre:\n"
                    f"{matched['title'][:130]}\n"
                    f"👉 {matched['url']}"
                )[:300]
                ref = models.ComAtprotoRepoStrongRef.Main(uri=post.uri, cid=post.cid)
                reply_ref = models.AppBskyFeedPost.ReplyRef(parent=ref, root=ref)
                client.send_post(text=reply_text, reply_to=reply_ref)
                entry["replied"] = True
            matches.append(entry)

    return {
        "success": True,
        "catalog_count": len(catalog),
        "queries_run": len(search_queries),
        "matches_found": len(matches),
        "matches": matches,
    }


def sync_catalog_to_db(db: Any) -> Dict[str, int]:
    """Ensure all verified products from real_catalog.json exist in PostgreSQL offers table."""
    from main import Offer
    from public_catalog import _price_value

    catalog = load_full_catalog()
    inserted = 0
    updated = 0
    for item in catalog:
        oid = item["id"][:100]
        raw_price = item.get("price")
        price_val = _price_value(raw_price) or 0.0

        existing = db.query(Offer).filter(Offer.offer_id == oid).first()
        if existing:
            existing.title = item["title"][:300]
            existing.affiliate_link = item["url"][:500]
            existing.image_url = (item.get("image_url") or "")[:500]
            if price_val > 0:
                existing.price = price_val
                existing.original_price = price_val
                existing.commission = round(price_val * 0.12, 2)
            existing.status = "active"
            existing.updated_at = datetime.utcnow()
            updated += 1
        else:
            db.add(Offer(
                offer_id=oid,
                title=item["title"][:300],
                description=item["title"],
                price=price_val,
                original_price=price_val,
                discount_pct=0.0,
                commission=round(price_val * 0.12, 2),
                affiliate_link=item["url"][:500],
                product_url=item["url"][:500],
                image_url=(item.get("image_url") or "")[:500],
                category="MLB_CATALOG",
                source=item.get("source", "real_catalog"),
                tracking_code=(item.get("tracking_code") or f"ml_alaizaguirre_{oid}")[:100],
                status="active",
                tags=json.dumps(item.get("keywords") or [], ensure_ascii=False),
            ))
            inserted += 1
    db.commit()
    return {"total_catalog": len(catalog), "inserted": inserted, "updated": updated}


def _bsky_post_web_url(handle: str, uri: str) -> str:
    post_rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
    return f"https://bsky.app/profile/{handle}/post/{post_rkey}" if post_rkey else uri


def _format_affiliate_reply(author: str, reply_text: Optional[str], affiliate_link: str) -> str:
    """Keep the product link and affiliate disclosure in a Bluesky-sized reply."""
    if not affiliate_link:
        return ""

    text = (reply_text or "").strip()
    if affiliate_link not in text:
        text = f"Oi @{author}! Achei esta opção no Mercado Livre:\n👉 {affiliate_link}"
    if "afiliado" not in text.casefold():
        text = f"{text}\nLink de afiliado."
    if len(text) > 300:
        text = f"Oi @{author}! Veja esta opção:\n👉 {affiliate_link}\nLink de afiliado."
    return text if len(text) <= 300 else ""


def publish_pending_bluesky_recommendations(
    db: Any,
    max_replies: int = 2,
) -> Dict[str, Any]:
    """Publish a bounded batch of saved Bluesky recommendations."""
    if max_replies <= 0:
        return {"success": True, "attempted": 0, "published": 0, "failed": []}

    handle = os.getenv("BSKY_HANDLE", "")
    password = os.getenv("BSKY_APP_PASSWORD", "")
    if _is_placeholder(handle) or _is_placeholder(password):
        return {"success": False, "error": "missing_auth", "attempted": 0, "published": 0, "failed": []}

    from atproto import Client, models
    from main import (
        Conversation,
        RECOMMENDATIONS_PENDING,
        RECOMMENDATIONS_PUBLISHED,
        RECOMMENDATIONS_STATUS_CHANGES,
    )

    pending = (
        db.query(Conversation)
        .filter(
            Conversation.channel == "bluesky",
            Conversation.recommendation_status == "pending",
        )
        .order_by(Conversation.created_at.asc())
        .limit(max_replies)
        .all()
    )
    if not pending:
        return {"success": True, "attempted": 0, "published": 0, "failed": []}

    client = Client()
    client.login(handle, password)

    published = 0
    failed = []
    for recommendation in pending:
        source_uri = str(recommendation.tweet_id or "")
        reply_text = _format_affiliate_reply(
            str(recommendation.author or "amigo"),
            recommendation.outbound,
            str(recommendation.affiliate_link or ""),
        )
        if not source_uri.startswith("at://") or not reply_text:
            failed.append({"id": recommendation.id, "error": "invalid_source_or_offer"})
            continue

        try:
            thread = client.app.bsky.feed.get_post_thread(
                params={"uri": source_uri, "depth": 0}
            )
            source_post = getattr(getattr(thread, "thread", None), "post", None)
            source_cid = getattr(source_post, "cid", None)
            if not source_cid:
                raise ValueError("source_post_cid_missing")

            source_ref = models.ComAtprotoRepoStrongRef.Main(
                uri=source_uri,
                cid=source_cid,
            )
            reply_ref = models.AppBskyFeedPost.ReplyRef(
                parent=source_ref,
                root=source_ref,
            )
            result = client.send_post(text=reply_text, reply_to=reply_ref)
            reply_uri = str(getattr(result, "uri", "") or "")
            recommendation.outbound = reply_text
            recommendation.recommendation_status = "published"
            recommendation.responded = True
            recommendation.responded_at = datetime.now(timezone.utc).replace(tzinfo=None)
            recommendation.response_url = _bsky_post_web_url(handle, reply_uri)
            recommendation.x_tweet_id = reply_uri[:100] or None
            db.commit()
            RECOMMENDATIONS_PUBLISHED.inc()
            RECOMMENDATIONS_STATUS_CHANGES.labels(recommendation_status="published").inc()
            published += 1
        except Exception as exc:
            db.rollback()
            logger.warning(
                "bsky_pending_reply_failed recommendation_id=%s error=%s",
                recommendation.id,
                type(exc).__name__,
            )
            failed.append({"id": recommendation.id, "error": type(exc).__name__})

    if published:
        RECOMMENDATIONS_PENDING.set(
            db.query(Conversation)
            .filter(Conversation.recommendation_status == "pending")
            .count()
        )

    return {
        "success": not failed,
        "attempted": len(pending),
        "published": published,
        "failed": failed,
    }


async def scan_bluesky_buyer_intents_ai(
    db: Any = None,
    queries: Optional[List[str]] = None,
    limit_per_query: int = 8,
    auto_reply: bool = False,
    max_replies: int = 2,
) -> Dict[str, Any]:
    """Scan Bluesky with local Ollama AI intent verification and DB logging."""
    from local_llm import (
        evaluate_buyer_intent,
        evaluate_intent_and_match,
        generate_natural_reply,
    )

    handle = os.getenv("BSKY_HANDLE", "")
    password = os.getenv("BSKY_APP_PASSWORD", "")
    if _is_placeholder(handle) or _is_placeholder(password):
        return {"success": False, "error": "missing_auth"}

    from atproto import Client, models
    client = Client()
    client.login(handle, password)

    catalog = load_full_catalog()
    search_queries = queries or [
        "onde comprar",
        "quero comprar",
        "alguém indica",
        "preciso comprar",
        "recomendação de compra",
    ]

    seen_uris = set()
    candidates = []
    for q in search_queries:
        res = client.app.bsky.feed.search_posts(params={"q": q, "lang": "pt", "limit": limit_per_query})
        for post in getattr(res, "posts", []) or []:
            uri = getattr(post, "uri", "")
            if not uri or uri in seen_uris:
                continue
            seen_uris.add(uri)
            record = getattr(post, "record", None)
            text = getattr(record, "text", "") if record else ""
            author = getattr(getattr(post, "author", None), "handle", "unknown")
            if author == handle:
                continue
            matched = match_catalog_product(text, catalog)
            candidates.append((post, uri, author, text, matched))

    verified_intents: List[Dict[str, Any]] = []
    verified_matches: List[Dict[str, Any]] = []
    replies_sent = 0

    for post, uri, author, text, matched in candidates:
        # Skip already processed posts in DB
        if db is not None:
            from main import Conversation
            already = db.query(Conversation).filter(
                Conversation.channel == "bluesky",
                Conversation.tweet_id == uri[-95:],
            ).first()
            if already:
                continue

        ai_eval = (
            await evaluate_intent_and_match(text, matched)
            if matched
            else await evaluate_buyer_intent(text)
        )
        if not ai_eval.get("real_intent"):
            continue

        has_product_match = bool(matched and ai_eval.get("product_match"))
        reply_text = (
            _format_affiliate_reply(
                author,
                await generate_natural_reply(author, text, matched, max_chars=270),
                str(matched["url"]),
            )
            if has_product_match
            else None
        )
        replied = False
        reply_url = None
        if has_product_match and auto_reply and replies_sent < max_replies:
            try:
                ref = models.ComAtprotoRepoStrongRef.Main(uri=post.uri, cid=post.cid)
                reply_ref = models.AppBskyFeedPost.ReplyRef(parent=ref, root=ref)
                sent = client.send_post(text=reply_text, reply_to=reply_ref)
                replied = True
                replies_sent += 1
                reply_url = _bsky_post_web_url(handle, getattr(sent, "uri", ""))
            except Exception as exc:
                logger.warning("bsky_reply_failed uri=%s err=%s", uri, exc)

        if db is not None:
            from main import Conversation
            from notifier import record_event
            conv = Conversation(
                lead_id=f"bsky_{author}"[:100],
                tweet_id=uri[-95:],
                author=author[:100],
                offer_id=str(matched["id"])[:100] if has_product_match else None,
                intent_product=text[:290] if has_product_match else None,
                match_title=str(matched["title"])[:290] if has_product_match else None,
                affiliate_link=str(matched["url"])[:490] if has_product_match else None,
                recommendation_status=(
                    "published" if replied else "pending"
                ) if has_product_match else "detected",
                response_url=reply_url,
                channel="bluesky",
                inbound=text,
                outbound=reply_text,
                stage=2 if replied else 1,
                tracking_code=(
                    str(matched.get("tracking_code") or "ml_bsky_alaizaguirre")[:100]
                    if has_product_match
                    else None
                ),
                response_time_sec=5,
                responded=replied,
                responded_at=datetime.utcnow() if replied else None,
                x_post_mode="bluesky_ai",
            )
            db.add(conv)
            db.commit()
            if has_product_match:
                record_event(
                    event_type="recommendation",
                    title=f"Bluesky {'Respondido' if replied else 'Detectado'} (@{author})",
                    description=str(matched["title"])[:200],
                    details={
                        "author": author,
                        "product": matched["title"],
                        "link": matched["url"],
                        "reply_url": reply_url,
                    },
                    tracking_code=conv.tracking_code,
                    db_session=db,
                )

        intent = {
            "author": author,
            "uri": uri,
            "text": text[:200],
            "matched_product": matched["title"] if has_product_match else None,
            "affiliate_url": matched["url"] if has_product_match else None,
            "ai_model": ai_eval.get("ai_model"),
            "ai_reason": ai_eval.get("reason"),
            "reply_text": reply_text if has_product_match else None,
            "replied": replied,
            "reply_url": reply_url,
        }
        verified_intents.append(intent)
        if has_product_match:
            verified_matches.append(intent)

    return {
        "success": True,
        "catalog_count": len(catalog),
        "candidates_checked": len(candidates),
        "intents_found": len(verified_intents),
        "new_intents": len(verified_intents),
        "verified_intents": verified_intents,
        "verified_matches": len(verified_matches),
        "replies_sent": replies_sent,
        "matches": verified_matches,
    }


async def scan_threads_buyer_intents_ai(
    db: Any,
    queries: Optional[List[str]] = None,
    limit_per_query: int = 8,
) -> Dict[str, Any]:
    """Search public Threads posts and persist verified purchase intents without replying."""
    from local_llm import (
        evaluate_buyer_intent,
        evaluate_intent_and_match,
        generate_natural_reply,
    )

    token = os.getenv("THREADS_ACCESS_TOKEN", "")
    handle = os.getenv("THREADS_USER_ID", "")
    if _is_placeholder(token) or _is_placeholder(handle):
        return {"success": False, "error": "missing_auth"}

    catalog = load_full_catalog()
    search_queries = queries or [
        "onde comprar",
        "quero comprar",
        "preciso comprar",
        "alguém indica",
        "recomendação de compra",
    ]
    fields = "id,text,permalink,timestamp,username,is_reply"
    posts_by_id: Dict[str, Dict[str, Any]] = {}

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            profile_response = await client.get(
                "https://graph.threads.com/v1.0/me",
                params={"fields": "id,username", "access_token": token},
            )
        except httpx.HTTPError as exc:
            logger.warning("threads_profile_check_failed error=%s", type(exc).__name__)
            return {"success": False, "error": f"threads_request_failed:{type(exc).__name__}"}

        if profile_response.is_error:
            return {
                "success": False,
                "error": "threads_auth_or_basic_permission_required",
            }
        profile = profile_response.json()
        if str(profile.get("id") or "") != handle:
            return {"success": False, "error": "threads_user_id_mismatch"}
        own_username = str(profile.get("username") or "").lower()

        for query in search_queries:
            try:
                response = await client.get(
                    "https://graph.threads.com/v1.0/keyword_search",
                    params={
                        "q": query,
                        "search_type": "RECENT",
                        "fields": fields,
                        "limit": min(max(limit_per_query, 1), 100),
                        "access_token": token,
                    },
                )
            except httpx.HTTPError as exc:
                logger.warning("threads_intent_search_failed error=%s", type(exc).__name__)
                return {"success": False, "error": f"threads_request_failed:{type(exc).__name__}"}

            if response.status_code in {400, 403}:
                return {
                    "success": False,
                    "error": "threads_keyword_search_permission_required",
                }
            if response.is_error:
                return {
                    "success": False,
                    "error": f"threads_api_http_{response.status_code}",
                }

            for post in response.json().get("data", []):
                post_id = str(post.get("id") or "")
                text = str(post.get("text") or "")
                if post_id and text:
                    posts_by_id.setdefault(post_id, post)

    candidates = []
    for post_id, post in posts_by_id.items():
        text = str(post.get("text") or "")
        if str(post.get("username") or "").lower() == own_username:
            continue
        matched = match_catalog_product(text, catalog)
        candidates.append((post_id, post, text, matched))

    verified_intents = []
    verified_matches = []
    for post_id, post, text, matched in candidates:
        from main import Conversation

        if db.query(Conversation).filter(
            Conversation.channel == "threads",
            Conversation.tweet_id == post_id,
        ).first():
            continue

        author = str(post.get("username") or "unknown")
        ai_eval = (
            await evaluate_intent_and_match(text, matched)
            if matched
            else await evaluate_buyer_intent(text)
        )
        if not ai_eval.get("real_intent"):
            continue

        has_product_match = bool(matched and ai_eval.get("product_match"))
        reply_text = (
            await generate_natural_reply(author, text, matched, max_chars=500)
            if has_product_match
            else None
        )
        conversation = Conversation(
            lead_id=f"threads_{author}"[:100],
            tweet_id=post_id[:100],
            author=author[:100],
            offer_id=str(matched["id"])[:100] if has_product_match else None,
            intent_product=text[:290] if has_product_match else None,
            match_title=str(matched["title"])[:290] if has_product_match else None,
            affiliate_link=str(matched["url"])[:490] if has_product_match else None,
            recommendation_status="pending" if has_product_match else "detected",
            response_url=str(post.get("permalink") or "")[:500],
            channel="threads",
            inbound=text,
            outbound=reply_text,
            stage=1,
            tracking_code=(
                str(matched.get("tracking_code") or "ml_threads_alaizaguirre")[:100]
                if has_product_match
                else None
            ),
            response_time_sec=5,
            responded=False,
        )
        db.add(conversation)
        db.commit()
        if has_product_match:
            from notifier import record_event

            record_event(
                event_type="recommendation",
                title=f"Threads intenção detectada (@{author})",
                description=str(matched["title"])[:200],
                details={
                    "author": author,
                    "product": matched["title"],
                    "link": matched["url"],
                    "source_url": post.get("permalink"),
                },
                tracking_code=conversation.tracking_code,
                db_session=db,
            )

        intent = {
            "id": post_id,
            "author": author,
            "text": text[:200],
            "matched_product": matched["title"] if has_product_match else None,
            "affiliate_url": matched["url"] if has_product_match else None,
            "source_url": post.get("permalink"),
            "ai_model": ai_eval.get("ai_model"),
        }
        verified_intents.append(intent)
        if has_product_match:
            verified_matches.append(intent)

    return {
        "success": True,
        "candidates_checked": len(candidates),
        "intents_found": len(verified_intents),
        "new_intents": len(verified_intents),
        "verified_intents": verified_intents,
        "verified_matches": len(verified_matches),
        "matches": verified_matches,
    }


async def run_multi_social_automation(
    db: Any,
    auto_reply_bluesky: bool = False,
    publish_pending_bluesky: bool = False,
    publish_catalog_offer: bool = True,
) -> Dict[str, Any]:
    """Full automated cycle: sync catalog, check Ollama/channels, scan intents, and publish."""
    from local_llm import get_ollama_status

    catalog_sync = sync_catalog_to_db(db)
    ollama = await get_ollama_status()
    channels_status = await check_all_channels_status()

    ready_channels = [
        name for name, info in channels_status.items()
        if info.get("ready") and name != "x_twitter"
    ]

    bsky_scan = None
    bsky_recommendations = None
    if "bluesky" in ready_channels:
        bsky_scan = await scan_bluesky_buyer_intents_ai(
            db=db,
            auto_reply=auto_reply_bluesky,
            max_replies=2,
        )
        if publish_pending_bluesky:
            already_replied = int((bsky_scan or {}).get("replies_sent", 0))
            bsky_recommendations = publish_pending_bluesky_recommendations(
                db,
                max_replies=max(0, 2 - already_replied),
            )

    published_offer = None
    if publish_catalog_offer and ready_channels:
        catalog = load_full_catalog()
        if catalog:
            idx = int(datetime.utcnow().timestamp() // 900) % len(catalog)
            product = catalog[idx]
            target_map = {
                "bluesky": "bluesky",
                "telegram": "telegram",
                "facebook_page": "facebook",
                "instagram_business": "instagram",
                "threads": "threads",
                "whatsapp_messaging": "whatsapp",
            }
            targets = [target_map[c] for c in ready_channels if c in target_map]
            if targets:
                published_offer = await publish_offer_to_channels(product, targets)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "catalog_sync": catalog_sync,
        "ollama": ollama,
        "ready_channels": ready_channels,
        "bluesky_scan": bsky_scan,
        "bluesky_recommendations": bsky_recommendations,
        "published_offer": published_offer,
    }

