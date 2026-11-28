#!/usr/bin/env python3
"""
Daemon de Monitoramento e Indicação Contínua no X (Twitter)
Executa em background, verifica novas intenções de compra no X,
identifica o produto no Mercado Livre com tracking_id SEU_TRACKING_ID
e dispara as respostas/indicações automaticamente.
"""

import os
import sys
import time
import json
import logging
import urllib.request
from datetime import datetime

# Configuração de logging
LOG_DIR = os.path.expanduser("~/workspace_trafego_pago/logs")
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(f"{LOG_DIR}/x_buyer_daemon.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("x_buyer_daemon")

FASTAPI_URL = os.getenv("FASTAPI_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")
INTERVAL_SECONDS = int(os.getenv("X_SCAN_INTERVAL_SEC", "300"))  # a cada 5 minutos por padrão


def call_fastapi(endpoint: str, method: str = "GET", payload: dict = None):
    url = f"{FASTAPI_URL}{endpoint}"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    data = json.dumps(payload).encode("utf-8") if payload else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        logger.error(f"Erro ao chamar {endpoint}: {e}")
        return None


def run_cycle():
    logger.info("Iniciando ciclo de verificação de intenções de compra no X...")
    result = call_fastapi("/v1/social/x/scan", method="POST", payload={})
    if not result:
        logger.warning("Falha ao obter resposta do endpoint /v1/social/x/scan")
        return

    scanned = result.get("total_scanned", 0)
    intents = result.get("intents_found", 0)
    logger.info(f"Ciclo concluído: {scanned} posts escaneados | {intents} intenções identificadas e respondidas.")

    for item in result.get("processed_items", []):
        if item.get("has_intent"):
            author = item.get("author")
            prod = item.get("product_detected")
            affiliate_link = item.get("affiliate_link")
            tracking = item.get("tracking_code")
            logger.info(f"✅ Indicação gerada para @{author}: '{prod}' -> {affiliate_link} (code: {tracking})")


def main():
    logger.info("🚀 X Buyer Intent Daemon iniciado com dados reais da conta 'SEU_TRACKING_ID'")
    logger.info(f"⏰ Intervalo de varredura: a cada {INTERVAL_SECONDS} segundos")

    while True:
        try:
            run_cycle()
        except Exception as e:
            logger.error(f"Exceção durante execução do ciclo: {e}")
        
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
