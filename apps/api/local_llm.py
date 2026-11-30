"""
Local Ollama LLM client for Buyer-Intent Classification,
Product Matching Verification, and Natural Reply/Post Generation.

Connects to the host's local Ollama instance (e.g. llama3.1:8b, qwen3:8b,
deepseek-r1:8b, huihui_ai/Qwen3.8-abliterated:27b) with graceful fallback.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("local_llm")

OLLAMA_CANDIDATE_URLS = [
    os.getenv("OLLAMA_BASE_URL", "").strip(),
    "http://172.17.0.1:11434",
    "http://host.docker.internal:11434",
    "http://localhost:11434",
]
DEFAULT_INTENT_MODEL = os.getenv("OLLAMA_INTENT_MODEL", "llama3.1:8b")
DEFAULT_COPY_MODEL = os.getenv("OLLAMA_COPY_MODEL", "qwen3:8b")


async def _find_ollama_url() -> Optional[str]:
    for url in OLLAMA_CANDIDATE_URLS:
        if not url:
            continue
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                r = await client.get(f"{url.rstrip('/')}/api/tags")
                if r.status_code == 200:
                    return url.rstrip("/")
        except Exception:
            continue
    return None


async def get_ollama_status() -> Dict[str, Any]:
    url = await _find_ollama_url()
    if not url:
        return {"available": False, "url": None, "models": []}
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{url}/api/tags")
            models = [m.get("name") for m in r.json().get("models", [])]
            return {
                "available": True,
                "url": url,
                "models": models,
                "intent_model": DEFAULT_INTENT_MODEL,
                "copy_model": DEFAULT_COPY_MODEL,
            }
    except Exception as exc:
        return {"available": False, "url": url, "error": str(exc), "models": []}


async def ollama_chat(
    prompt: str,
    model: Optional[str] = None,
    system: Optional[str] = None,
    timeout: float = 25.0,
) -> Optional[str]:
    url = await _find_ollama_url()
    if not url:
        return None

    chosen_model = model or DEFAULT_INTENT_MODEL
    messages: List[Dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{url}/api/chat",
                json={
                    "model": chosen_model,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": 0.3},
                },
            )
            if resp.status_code == 200:
                return (resp.json().get("message") or {}).get("content", "").strip()
    except Exception as exc:
        logger.warning("ollama_chat_failed model=%s err=%s", chosen_model, exc)
    return None


async def evaluate_intent_and_match(
    post_text: str,
    candidate_product: Dict[str, Any],
) -> Dict[str, Any]:
    """Use local Ollama AI to confirm real buying intent and product relevance."""
    prompt = (
        "Analise o post em português abaixo e responda APENAS em JSON válido com as chaves "
        '{"real_intent": true/false, "product_match": true/false, "reason": "curta"}.\n'
        "Regras:\n"
        "- real_intent = true SOMENTE se a pessoa realmente quer comprar, busca indicação ou preço de um produto.\n"
        "- real_intent = false se for piada, metáfora, notícia, política ou compra de comida cotidiana (ex: comprar pão).\n"
        "- product_match = true SOMENTE se o produto candidato do catálogo realmente atende o que a pessoa quer.\n\n"
        f'Post: "{post_text[:350]}"\n'
        f'Produto candidato: "{candidate_product.get("title", "")}"\n'
    )
    raw = await ollama_chat(prompt, model=DEFAULT_INTENT_MODEL, timeout=20.0)
    if raw:
        try:
            start = raw.find("{")
            end = raw.rfind("}")
            if start != -1 and end != -1:
                parsed = json.loads(raw[start : end + 1])
                return {
                    "real_intent": bool(parsed.get("real_intent")),
                    "product_match": bool(parsed.get("product_match")),
                    "reason": str(parsed.get("reason", ""))[:120],
                    "ai_model": DEFAULT_INTENT_MODEL,
                }
        except Exception:
            pass

    # Deterministic fallback if LLM output wasn't valid JSON
    return {
        "real_intent": True,
        "product_match": True,
        "reason": "heuristic_match",
        "ai_model": "heuristic",
    }


async def evaluate_buyer_intent(post_text: str) -> Dict[str, Any]:
    """Verify buying intent independently of whether the catalog has a match."""
    prompt = (
        "Analise o post em português abaixo e responda APENAS em JSON válido com "
        '{"real_intent": true/false, "reason": "curta"}.\n'
        "Marque real_intent como true somente se a pessoa busca comprar, preço ou indicação "
        "de um produto. Desconsidere piadas, notícias, metáforas e compras cotidianas.\n"
        f'Post: "{post_text[:350]}"\n'
    )
    raw = await ollama_chat(prompt, model=DEFAULT_INTENT_MODEL, timeout=20.0)
    if raw:
        try:
            start = raw.find("{")
            end = raw.rfind("}")
            if start != -1 and end != -1:
                parsed = json.loads(raw[start : end + 1])
                if isinstance(parsed.get("real_intent"), bool):
                    return {
                        "real_intent": parsed["real_intent"],
                        "reason": str(parsed.get("reason", ""))[:120],
                        "ai_model": DEFAULT_INTENT_MODEL,
                    }
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass

    from x_buyer_agent import extract_buyer_intent

    return {
        "real_intent": extract_buyer_intent(post_text) is not None,
        "reason": "heuristic_fallback",
        "ai_model": "heuristic",
    }


async def generate_natural_reply(
    author: str,
    post_text: str,
    product: Dict[str, Any],
    max_chars: int = 280,
) -> str:
    """Generate a natural PT-BR affiliate reply using local Ollama AI."""
    title = product.get("title", "Oferta Mercado Livre")
    url = product.get("url", "")
    price = product.get("price") or ""
    price_txt = f" (R$ {price})" if price and not str(price).startswith("R$") else (f" ({price})" if price else "")

    prompt = (
        f"Escreva uma resposta curta, simpática e natural em português (máximo 180 caracteres, SEM o link) "
        f"para @{author} que postou: \"{post_text[:200]}\".\n"
        f"Recomende este produto do Mercado Livre: {title}{price_txt}.\n"
        "Não invente especificações. Não use hashtags demais. Retorne APENAS a frase."
    )
    ai_text = await ollama_chat(prompt, model=DEFAULT_COPY_MODEL, timeout=20.0)
    if ai_text:
        clean = ai_text.strip().strip('"').replace("\n", " ")
        # Remove thinking tags if a reasoning model was configured
        if "</think>" in clean:
            clean = clean.split("</think>")[-1].strip()
        candidate = f"@{author} {clean}\n👉 {url}"
        if len(candidate) <= max_chars:
            return candidate

    short_title = title[:120] + ("..." if len(title) > 120 else "")
    return f"Oi @{author}! Achei essa opção no Mercado Livre{price_txt}: {short_title}\n👉 {url}"[:max_chars]
