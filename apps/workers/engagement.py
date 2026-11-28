#!/usr/bin/env python3
# =========================================================================
# Engagement Worker - Handles community replies and interactions
# =========================================================================

"""
Engagement Worker processes incoming mentions/comments from communities
and generates appropriate responses via LLM, with safety validation.
"""

import os
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

import httpx
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("engagement_worker")

FASTAPI_BASE_URL = os.environ.get("FASTAPI_BASE_URL", "http://api:8000")
LLM_CHAT_ENDPOINT = os.environ.get("LLM_CHAT_ENDPOINT", f"{FASTAPI_BASE_URL}/internal/llm/chat")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")


PROHIBITED_TERMS = [
    "resultado garantido", "lucro certo", "dinheiro rápido",
    "ganhe dinheiro dormindo", "renda passiva garantida"
]


class MentionData(BaseModel):
    id: str
    platform: str
    author: str
    text: str
    url: Optional[str] = None
    timestamp: Optional[str] = None


async def get_active_context() -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{FASTAPI_BASE_URL}/v1/context/active")
        response.raise_for_status()
        return response.json()


async def generate_reply(mention: MentionData, context: Dict[str, Any]) -> Optional[str]:
    """Generate reply using LLM."""
    payload = context.get("context_payload", {})
    scripts = payload.get("scripts", {})
    guardrails = payload.get("guardrails", {})
    tone = payload.get("agent_runtime_config", {}).get("tone_guidelines", {})

    prompt = f"""
Você é um especialista da marca respondendo a menções/comentários em comunidades.
Responda de forma natural, útil e alinhada ao tom de voz da marca.
NUNCA faça venda direta; apenas ajude, eduque ou direcione sutilmente.

Tom de voz: {tone}
Termos proibidos: {guardrails.get('prohibited_claims', [])}

Plataforma: {mention.platform}
Autor: {mention.author}
Conteúdo: {mention.text}

Responda APENAS com o texto da resposta (máx 280 chars para Twitter, 2000 para outros).
"""

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            LLM_CHAT_ENDPOINT,
            json={"prompt": prompt, "max_tokens": 300, "temperature": 0.7}
        )
        response.raise_for_status()
        result = response.json()

    reply_text = (result.get("text") or result.get("output") or result.get("response") or "").strip()
    return reply_text if reply_text else None


def validate_reply_safety(reply_text: str) -> tuple[bool, Optional[str]]:
    """Validate reply against safety rules."""
    if len(reply_text) < 5:
        return False, "length_issue: too short"
    if len(reply_text) > 3000:
        return False, "length_issue: too long"

    lower = reply_text.lower()
    for term in PROHIBITED_TERMS:
        if term in lower:
            return False, f"prohibited_terms: {term}"

    return True, None


async def log_publication(
    mention: MentionData,
    reply_text: str,
    context_version: str,
    offer_id: Optional[str],
    status: str = "PUBLISHED"
) -> Dict[str, Any]:
    """Log reply as publication."""
    publication_id = f"reply_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{mention.id[:8]}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/v1/organic/publications",
            json={
                "publication_id": publication_id,
                "context_version": context_version,
                "offer_id": offer_id,
                "mode": "COMMUNITY_REPLY",
                "channel": mention.platform,
                "community_or_topic": mention.platform,
                "source_prompt_ref": "engagement_reply",
                "published_text": reply_text,
                "cta_included": False,
                "status": status,
            }
        )
        response.raise_for_status()
        return response.json()


async def send_alert(alert_type: str, data: Dict[str, Any]):
    """Send alert to Telegram/Slack."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            await client.post(
                f"{FASTAPI_BASE_URL}/v1/alerts/engagement",
                json={"type": alert_type, **data, "timestamp": datetime.now(timezone.utc).isoformat()}
            )
        except Exception as e:
            logger.warning(f"Failed to send alert: {e}")


async def process_mention(mention: MentionData) -> Dict[str, Any]:
    """Process a single mention."""
    logger.info(f"Processing mention from {mention.author} on {mention.platform}")

    context = await get_active_context()
    context_version = context.get("context_version", "unknown")
    payload = context.get("context_payload", {})

    # Generate reply
    reply_text = await generate_reply(mention, context)
    if not reply_text:
        return {"processed": False, "reason": "no_reply_generated"}

    # Validate safety
    safe, reason = validate_reply_safety(reply_text)
    if not safe:
        logger.warning(f"Reply blocked: {reason}")
        await send_alert("REPLY_BLOCKED", {
            "platform": mention.platform,
            "author": mention.author,
            "original_text": mention.text,
            "reason": reason,
            "blocked_reply": reply_text,
        })
        return {"processed": False, "reason": reason, "blocked": True}

    # Log publication
    offer_id = None  # Could be determined from context
    await log_publication(mention, reply_text, context_version, offer_id)

    # Send alert
    await send_alert("COMMUNITY_REPLY", {
        "platform": mention.platform,
        "author": mention.author,
        "original_text": mention.text,
        "reply_text": reply_text,
    })

    logger.info(f"Reply processed and logged for {mention.author}")
    return {"processed": True, "reply": reply_text}


async def listen_for_mentions():
    """Listen for mentions (polling or webhook handler)."""
    # This would be triggered by n8n webhook or polling
    # For standalone run, we'd poll a queue or check for new mentions
    logger.info("Engagement worker running - waiting for mentions...")
    # In production, this connects to NATS/Redis queue or webhook endpoint
    return {"status": "listening"}


def main():
    try:
        result = asyncio.run(listen_for_mentions())
        print(f"Engagement worker: {result}")
    except Exception as e:
        logger.error(f"Engagement worker failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()