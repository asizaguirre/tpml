#!/usr/bin/env python3
"""
Daemon que roda a cada 6h para buscar novos produtos do Mercado Livre
e enviar ofertas para o FastAPI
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

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/ml_fetcher.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

CONFIG_FILE = Path("/app/data/mercadolivre/affiliate_config.json")
ACTIVE_OFFERS_FILE = Path("/app/data/mercadolivre/offers/active_offers.json")
FASTAPI_URL = os.getenv("FASTAPI_URL", "http://fastapi:8000")
FASTAPI_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")

def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)

def fetch_and_process():
    logger.info("🔄 Iniciando busca de produtos ML Affiliate...")

    try:
        # Importar e executar o fetcher
        sys.path.insert(0, "/app")
        from fetch_ml_products import main as fetch_main

        fetch_main()
        logger.info("✅ Busca concluída com sucesso")

        # Enviar ofertas novas para o FastAPI
        sync_offers_to_api()

    except (Exception, SystemExit) as e:
        logger.error(f"❌ Erro na busca: {e}")

def sync_offers_to_api():
    """Sincroniza ofertas ativas com o FastAPI"""
    if not ACTIVE_OFFERS_FILE.exists():
        logger.warning("Arquivo de ofertas ativas não encontrado")
        return

    with open(ACTIVE_OFFERS_FILE) as f:
        offers = json.load(f)

    logger.info(f"📤 Sincronizando {len(offers)} ofertas com FastAPI...")

    headers = {
        "Authorization": f"Bearer {FASTAPI_KEY}",
        "Content-Type": "application/json"
    }

    for offer in offers:
        if offer.get("status") != "active":
            continue

        try:
            resp = requests.post(
                f"{FASTAPI_URL}/v1/offers/upsert",
                json=offer,
                headers=headers,
                timeout=10
            )
            if resp.status_code in (200, 201):
                logger.debug(f"✅ Oferta {offer['offer_id']} sincronizada")
            else:
                logger.warning(f"⚠️ Falha ao sincronizar {offer['offer_id']}: {resp.status_code}")
        except Exception as e:
            logger.error(f"❌ Erro ao sincronizar {offer['offer_id']}: {e}")

    logger.info("✅ Sincronização concluída")

def main():
    logger.info("🚀 ML Fetcher Daemon iniciado")
    logger.info(f"⏰ Intervalo: a cada 6 horas")

    # Executar imediatamente na primeira vez
    fetch_and_process()

    # Agendar execuções periódicas
    schedule.every(6).hours.do(fetch_and_process)

    # Loop principal
    while True:
        schedule.run_pending()
        time.sleep(60)

if __name__ == "__main__":
    main()
