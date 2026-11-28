#!/usr/bin/env python3
"""
Adiciona um produto do Mercado Livre diretamente como oferta de afiliado.
Uso: python3 scripts/add_product.py "https://www.mercadolivre.com.br/..." 199.90 "Título do Produto"
"""

import sys
import json
import re
from pathlib import Path
import requests
import os

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CUSTOM_FILE = PROJECT_ROOT / "data" / "mercadolivre" / "custom_products.json"
CONFIG_FILE = PROJECT_ROOT / "data" / "mercadolivre" / "affiliate_config.json"
CUSTOM_FILE.parent.mkdir(parents=True, exist_ok=True)
FASTAPI_URL = os.getenv("FASTAPI_URL", "http://localhost:8000")
API_KEY = os.getenv("FASTAPI_API_KEY", "")

def main():
    if len(sys.argv) < 3:
        print("Uso: python3 scripts/add_product.py <URL_PRODUTO> <PRECO> [TITULO] [CATEGORIA]")
        print("Exemplo: python3 scripts/add_product.py 'https://www.mercadolivre.com.br/p/MLB12345678' 249.90 'Fone Bluetooth Pro'")
        sys.exit(1)

    url = sys.argv[1].split("?")[0]
    price = float(sys.argv[2])
    title = sys.argv[3] if len(sys.argv) > 3 else "Produto Mercado Livre"
    category = sys.argv[4] if len(sys.argv) > 4 else "MLB1051"

    mlb_match = re.search(r"MLB-?(\d+)", url)
    item_id = f"MLB{mlb_match.group(1)}" if mlb_match else f"MLB{int(price * 100)}"

    with open(CONFIG_FILE) as f:
        config = json.load(f)

    tracking_id = config.get("tracking_id", "SEU_TRACKING_ID")
    commission = round(price * config.get("commission_rate", 0.12), 2)
    affiliate_link = f"https://www.mercadolivre.com.br/social/affiliate/redirect?tracking_id={tracking_id}&url={url}"

    offer = {
        "offer_id": f"ml-{category}-{item_id}",
        "title": title[:80],
        "description": f"🔥 {title}\n💰 Por apenas R$ {price:.2f}\n🛒 Compre aqui: {affiliate_link}",
        "price": price,
        "original_price": round(price * 1.3, 2),
        "discount_pct": 23.0,
        "commission": commission,
        "affiliate_link": affiliate_link,
        "product_url": url,
        "image_url": "",
        "category": category,
        "source": "mercadolivre_affiliate",
        "tracking_code": f"ml_{tracking_id}_{item_id}",
        "status": "active",
        "tags": ["afiliado", "mercadolivre", category]
    }

    # Salvar em custom_products
    custom = []
    if CUSTOM_FILE.exists():
        with open(CUSTOM_FILE) as f:
            try:
                custom = json.load(f)
            except Exception:
                custom = []

    custom = [c for c in custom if c.get("id") != item_id]
    custom.append({
        "id": item_id,
        "title": title,
        "price": price,
        "original_price": round(price * 1.3, 2),
        "permalink": url,
        "thumbnail": "",
        "category_id": category,
        "seller_nickname": "OFICIAL",
        "seller_reputation": "green",
        "available_quantity": 50
    })

    with open(CUSTOM_FILE, "w") as f:
        json.dump(custom, f, indent=2, ensure_ascii=False)

    # Enviar direto pro FastAPI
    try:
        resp = requests.post(
            f"{FASTAPI_URL}/v1/offers/upsert",
            json=offer,
            headers={"Authorization": f"Bearer {API_KEY}"},
            timeout=5
        )
        if resp.status_code == 200:
            print(f"✅ Oferta adicionada com sucesso no sistema!")
            print(f"📦 ID: {offer['offer_id']}")
            print(f"💰 Preço: R$ {price:.2f} | Comissão: R$ {commission:.2f}")
            print(f"🔗 Link Afiliado gerado: {affiliate_link}")
        else:
            print(f"⚠️ Salvo localmente, API retornou: {resp.status_code}")
    except Exception as e:
        print(f"⚠️ Salvo localmente. Erro ao sincronizar com API: {e}")

if __name__ == "__main__":
    main()
