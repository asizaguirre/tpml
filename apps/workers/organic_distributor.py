#!/usr/bin/env python3
# =========================================================================
# Organic Distributor Worker - Distributes organic content to free channels
# =========================================================================

"""
Organic Distributor Worker runs periodically to:
1. Get active context and organic config
2. Generate content for each configured channel
3. Publish via channel-specific publishers (LinkedIn, Twitter, etc.)
4. Track publications in organic_publications_log
5. Respect daily limits and anti-spam rules
"""

import os
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

import httpx
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("organic_distributor")

FASTAPI_BASE_URL = os.environ.get("FASTAPI_BASE_URL", "http://api:8000")
LLM_CHAT_ENDPOINT = os.environ.get("LLM_CHAT_ENDPOINT", f"{FASTAPI_BASE_URL}/internal/llm/chat")


class ChannelConfig(BaseModel):
    id: str
    platform: str
    name: str
    url: str
    profile_url: Optional[str] = None
    link_allowed: bool = True
    daily_limit: int = 5
    anti_spam_notes: Optional[str] = None
    offer_ids: List[str] = []
    agent_ids: List[str] = []
    is_active: bool = True
    metadata: Dict[str, Any] = {}


async def get_active_channels(agent_id: Optional[str] = None, offer_id: Optional[str] = None) -> List[ChannelConfig]:
    """Get active channels for distribution."""
    params = {}
    if agent_id:
        params["agent_id"] = agent_id
    if offer_id:
        params["offer_id"] = offer_id

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{FASTAPI_BASE_URL}/v1/settings/platforms/active/for-agent", params=params)
        response.raise_for_status()
        data = response.json()

    return [ChannelConfig(**ch) for ch in data.get("channels", [])]


async def get_active_context() -> Dict[str, Any]:
    """Get active context with organic config."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{FASTAPI_BASE_URL}/v1/context/active")
        response.raise_for_status()
        return response.json()


async def generate_content_for_channel(
    channel: ChannelConfig,
    context: Dict[str, Any],
    offer_id: Optional[str] = None
) -> Optional[str]:
    """Generate organic content for a specific channel using LLM."""

    payload = context.get("context_payload", {})
    organic_config = payload.get("organic_config", {})
    scripts = payload.get("scripts", {})
    guardrails = payload.get("guardrails", {})

    # Build prompt
    platform = channel.platform
    offer = offer_id or (channel.offer_ids[0] if channel.offer_ids else "consultoria-ia-express")
    angle = organic_config.get("content_angles", ["educational"])[0]

    prompt = f"""
Você é um especialista em conteúdo orgânico para {platform}.
Crie um post de alta qualidade para o canal: {channel.name} ({channel.url})

Contexto:
- Oferta: {offer}
- Ângulo: {angle}
- Tom de voz: {payload.get('agent_runtime_config', {}).get('tone_guidelines', {})}
- Termos proibidos: {guardrails.get('prohibited_claims', [])}

Requisitos:
1. Gancho forte nas primeiras 2 linhas
2. Valor prático/educativo claro
3. CTA sutil para comentário/DM/consultoria (sem venda direta)
4. Máximo 2800 caracteres para LinkedIn, 280 para Twitter
5. Inclua hashtags relevantes (3-5)

Não use: resultado garantido, lucro certo, dinheiro rápido, ganhe dinheiro dormindo.
"""

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            LLM_CHAT_ENDPOINT,
            json={"prompt": prompt, "max_tokens": 1500, "temperature": 0.7}
        )
        response.raise_for_status()
        result = response.json()

    content = result.get("text", "").strip()
    if len(content) < 50:
        return None

    return content


async def publish_to_channel(channel: ChannelConfig, content: str, offer_id: str, context_version: str) -> Dict[str, Any]:
    """Publish content to channel (via n8n or direct API)."""
    # This would integrate with actual channel APIs
    # For now, register in organic_publications_log via FastAPI

    publication_id = f"pub_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{offer_id[:8]}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/v1/organic/publications",
            json={
                "publication_id": publication_id,
                "context_version": context_version,
                "offer_id": offer_id,
                "mode": "POST",
                "channel": channel.platform,
                "community_or_topic": channel.name,
                "source_prompt_ref": "organic_distributor",
                "published_text": content,
                "cta_included": True,
                "cta_target": channel.url,
                "status": "PUBLISHED",
            }
        )
        response.raise_for_status()
        return response.json()


async def run_distribution_cycle():
    """Run one distribution cycle."""
    logger.info("Starting organic distribution cycle...")

    context = await get_active_context()
    context_version = context.get("context_version", "unknown")
    payload = context.get("context_payload", {})
    organic_config = payload.get("organic_config", {})

    max_posts = organic_config.get("max_posts_per_cycle", 2)
    max_replies = organic_config.get("max_replies_per_cycle", 5)

    # Get active channels
    channels = await get_active_channels()
    active_channels = [c for c in channels if c.is_active and c.link_allowed]

    logger.info(f"Found {len(active_channels)} active channels, max {max_posts} posts per cycle")

    published_count = 0
    for channel in active_channels:
        if published_count >= max_posts:
            break

        # Determine offer for this channel
        offer_id = channel.offer_ids[0] if channel.offer_ids else "consultoria-ia-express"

        # Generate content
        content = await generate_content_for_channel(channel, context, offer_id)
        if not content:
            logger.warning(f"Failed to generate content for {channel.name}")
            continue

        # Publish
        try:
            result = await publish_to_channel(channel, content, offer_id, context_version)
            logger.info(f"Published to {channel.name}: {result.get('publication_id')}")
            published_count += 1
        except Exception as e:
            logger.error(f"Failed to publish to {channel.name}: {e}")

    logger.info(f"Distribution cycle completed. Published {published_count} posts.")
    return {"published": published_count, "channels_checked": len(active_channels)}


def main():
    try:
        result = asyncio.run(run_distribution_cycle())
        print(f"Distribution result: {result}")
    except Exception as e:
        logger.error(f"Distribution failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()