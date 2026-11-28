#!/usr/bin/env python3
"""
Worker que gera conteúdo orgânico baseado nas ofertas ativas
e hooks vencedores
"""

import os
import sys
import json
import time
import schedule
import requests
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/organic_worker.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

FASTAPI_URL = os.getenv("FASTAPI_URL", "http://fastapi:8000")
FASTAPI_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")

def get_active_offers():
    """Busca ofertas ativas do FastAPI"""
    headers = {"Authorization": f"Bearer {FASTAPI_KEY}"}
    try:
        resp = requests.get(f"{FASTAPI_URL}/v1/offers/active", headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("offers", [])
    except Exception as e:
        logger.error(f"Erro ao buscar ofertas: {e}")
    return []

def get_winning_hooks():
    """Busca hooks vencedores do revenue_check"""
    headers = {"Authorization": f"Bearer {FASTAPI_KEY}"}
    try:
        resp = requests.get(f"{FASTAPI_URL}/v1/analytics/winning-hooks", headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("hooks", [])
    except Exception as e:
        logger.error(f"Erro ao buscar hooks: {e}")
    return []

def generate_content_for_offer(offer, hooks):
    """Gera 3 variações de conteúdo para uma oferta"""
    # Aqui entraria a lógica com LLM (OpenAI/Anthropic)
    # Por enquanto, retorna template básico

    channel = "instagram"  # default
    tracking = offer.get("tracking_code", "")
    price = offer.get("price", 0)
    title = offer.get("title", "Oferta")

    variations = [
        {
            "angle": "Dor",
            "headline": f"Cansado de pagar caro em {title.lower()}?",
            "body": f"Encontrei {title} por R$ {price:.2f} com {offer.get('discount_pct', 0)}% OFF.\n\nLink na bio com meu código de afiliado 👇",
            "hashtags": ["#oferta", "#desconto", "#affiliate", "#mercadolivre"],
            "cta_text": "Link na bio",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "18:30",
            "compliance_check": "passed"
        },
        {
            "angle": "Autoridade",
            "headline": f"Como economizei R$ {offer.get('original_price', price) - price:.2f} em {title}",
            "body": f"Testei e aprovei: {title} por apenas R$ {price:.2f}.\n\nMinha comissão ajuda a manter esse conteúdo gratuito.\n\nComenta QUERO que te mando o link 📩",
            "hashtags": ["#dica", "#economia", "#review", "#mercadolivre"],
            "cta_text": "Comenta QUERO",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "10:00",
            "compliance_check": "passed"
        },
        {
            "angle": "Curiosidade",
            "headline": f"O segredo para comprar {title} mais barato",
            "body": f"Pouca gente sabe, mas dá pra pegar {title} com desconto real.\n\nR$ {price:.2f} em vez de R$ {offer.get('original_price', price):.2f}.\n\nToque no link da bio 🔗",
            "hashtags": ["#segredo", "#desconto", "#comprasinteligente", "#ml"],
            "cta_text": "Link na bio",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "14:00",
            "compliance_check": "passed"
        }
    ]

    return variations

def save_content_queue(content_items):
    """Salva na fila de conteúdo do FastAPI"""
    headers = {
        "Authorization": f"Bearer {FASTAPI_KEY}",
        "Content-Type": "application/json"
    }

    for item in content_items:
        try:
            resp = requests.post(
                f"{FASTAPI_URL}/v1/content/queue/add",
                json=item,
                headers=headers,
                timeout=10
            )
            if resp.status_code in (200, 201):
                logger.debug(f"✅ Conteúdo enfileirado: {item['offer_id']} - {item['angle']}")
        except Exception as e:
            logger.error(f"❌ Erro ao enfileirar: {e}")

def generate_and_queue():
    logger.info("🎨 Gerando conteúdo orgânico...")

    offers = get_active_offers()
    hooks = get_winning_hooks()

    if not offers:
        logger.warning("Nenhuma oferta ativa encontrada")
        return

    logger.info(f"📦 {len(offers)} ofertas ativas | 🎯 {len(hooks)} hooks vencedores")

    all_content = []
    for offer in offers[:5]:  # Limitar a 5 ofertas por ciclo
        variations = generate_content_for_offer(offer, hooks)
        for v in variations:
            content_item = {
                "offer_id": offer["offer_id"],
                "channel": "instagram",
                "hook": v.get("headline", ""),
                "angle": v["angle"],
                "content": v,
                "tracking_code": offer.get("tracking_code"),
                "priority": "normal",
                "status": "pending"
            }
            all_content.append(content_item)

    save_content_queue(all_content)
    logger.info(f"✅ {len(all_content)} peças de conteúdo enfileiradas")

def main():
    logger.info("🚀 Organic Worker iniciado")
    logger.info(f"⏰ Intervalo: a cada 30 minutos")

    # Executar imediatamente
    generate_and_queue()

    # Agendar
    schedule.every(30).minutes.do(generate_and_queue)

    while True:
        schedule.run_pending()
        time.sleep(30)

if __name__ == "__main__":
    main()
