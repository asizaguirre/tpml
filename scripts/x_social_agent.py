#!/usr/bin/env python3
"""
CLI & Worker: X (Twitter) Social Buyer Intent Agent
Monitora posts no X/Twitter, detecta intenção de compra, identifica o produto
no Mercado Livre e responde com o link de afiliado oficial (SEU_TRACKING_ID).

Uso:
  python3 scripts/x_social_agent.py test "onde comprar um fone bluetooth"
  python3 scripts/x_social_agent.py scan
  python3 scripts/x_social_agent.py history
"""

import sys
import json
import urllib.request
import urllib.parse
import os
from datetime import datetime

FASTAPI_URL = os.getenv("FASTAPI_URL", "http://localhost:8000")
API_KEY = os.getenv("FASTAPI_API_KEY", "")


def make_request(endpoint: str, method: str = "GET", data: dict = None):
    url = f"{FASTAPI_URL}{endpoint}"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    body = json.dumps(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"❌ Erro na requisição para {endpoint}: {e}")
        return None


def test_phrase(phrase: str, author: str = "usuario_teste"):
    print(f"\n🔍 Analisando frase: \"{phrase}\" (Autor: @{author})")
    result = make_request("/v1/social/x/process-intent", method="POST", data={
        "tweet_id": f"x_cli_{int(datetime.now().timestamp())}",
        "author": author,
        "text": phrase,
        "style": 1
    })

    if not result:
        return

    if not result.get("has_intent"):
        print("⚠️ Nenhuma intenção de compra identificada.")
        return

    print("=" * 65)
    print(f"✅ INTENÇÃO DE COMPRA DETECTADA!")
    print(f"📦 Produto Identificado:  {result.get('product_detected')}")
    print(f"🏷️  Conta de Afiliado:    {result.get('tracking_id')}")
    print(f"🔗 Link de Afiliado ML:   {result.get('affiliate_link')}")
    print(f"📌 Tracking Code:         {result.get('tracking_code')}")
    print("-" * 65)
    print(f"💬 Resposta Formatada para o X ({len(result.get('reply_text', ''))} chars):")
    print(f"   {result.get('reply_text')}")
    print("-" * 65)
    print(f"🐦 Link da Resposta no X:  {result.get('x_reply_url')}")
    print("=" * 65)


def scan_tweets():
    print("\n🚀 Escaneando tweets do X com termos de intenção de compra...")
    result = make_request("/v1/social/x/scan", method="POST", data={})
    if not result:
        return

    print(f"📊 Total escaneado: {result.get('total_scanned')}")
    print(f"🎯 Intenções encontradas e respondidas: {result.get('intents_found')}\n")

    for item in result.get("processed_items", []):
        if item.get("has_intent"):
            print(f"👤 @{item.get('author')}: \"{item.get('product_detected')}\"")
            print(f"   🔗 {item.get('affiliate_link')}")
            print(f"   💬 {item.get('reply_text')}")
            print(f"   🐦 {item.get('x_reply_url')}\n")


def show_history():
    print("\n📜 Histórico de Respostas no X (Twitter):")
    result = make_request("/v1/social/x/history", method="GET")
    if not result:
        return

    history = result.get("history", [])
    print(f"Total de registros: {len(history)}\n")
    for h in history[:10]:
        print(f"[{h.get('created_at')}] Lead: {h.get('lead_id')}")
        print(f"  📥 Inbound:  \"{h.get('inbound_tweet')}\"")
        print(f"  📤 Outbound: \"{h.get('outbound_reply')}\"")
        print(f"  🏷️ Tracking: {h.get('tracking_code')}\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scan"
    if cmd == "test":
        phrase = sys.argv[2] if len(sys.argv) > 2 else "alguém sabe onde comprar um fone bluetooth?"
        author = sys.argv[3] if len(sys.argv) > 3 else "usuario_x"
        test_phrase(phrase, author)
    elif cmd == "history":
        show_history()
    elif cmd == "scan":
        scan_tweets()
    else:
        print("Uso: python3 scripts/x_social_agent.py [test <frase> | scan | history]")
