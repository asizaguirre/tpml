#!/usr/bin/env python3
"""
CLI para Busca REAL de Tweets no X (Twitter) com Intenção de Compra
Usa a API v2 do X para buscar tweets reais recentes, filtra por intenção
de compra + match no catálogo comissionado do Mercado Livre, e responde.

Uso:
  python3 scripts/x_real_search.py search           # Busca tweets reais e mostra resultados
  python3 scripts/x_real_search.py search --reply   # Busca e responde automaticamente
  python3 scripts/x_real_search.py queries          # Mostra queries que seriam usadas
  python3 scripts/x_real_search.py test "frase"     # Testa detecção de intenção
"""

import os
import sys
import json
import asyncio
import logging
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Carregar .env do projeto
load_dotenv(Path(__file__).parent.parent / ".env")

# Adicionar path do projeto
sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.api.x_buyer_agent import (
    extract_buyer_intent,
    generate_affiliate_link,
    format_x_reply,
    load_affiliate_tracking_id,
    load_verified_catalog,
    match_real_catalog,
    build_catalog_search_queries,
    search_x_recent_tweets,
    search_x_buyer_intents_real,
    process_real_x_tweets,
    post_to_x,
    build_x_web_intent_url,
    REAL_AFFILIATE_CATALOG
)

# Configuração
FASTAPI_URL = os.getenv("FASTAPI_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")

# Logging
LOG_DIR = Path.home() / "workspace_trafego_pago" / "logs"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "x_real_search.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("x_real_search")


def show_catalog_summary():
    """Mostra resumo do catálogo comissionado."""
    catalog = load_verified_catalog()
    print(f"\n📦 CATÁLOGO COMISSIONADO ({len(catalog)} produtos verificados)")
    print("=" * 70)
    for i, item in enumerate(catalog, 1):
        status = "✅" if item.get("verified") and item.get("status", "active") == "active" else "⚠️"
        title = item.get("title", "Sem título")[:55]
        price = item.get("price", 0)
        kw_count = len(item.get("keywords", []))
        print(f"  {i:2d}. {status} {title}... | R$ {price:,.2f} | {kw_count} keywords | {item.get('tracking_code', 'N/A')}")
    print("=" * 70)


def show_search_queries():
    """Mostra as queries de busca que serão usadas."""
    queries = build_catalog_search_queries()
    print(f"\n🔍 QUERIES DE BUSCA NO X ({len(queries)} queries)")
    print("=" * 70)
    for i, q in enumerate(queries, 1):
        print(f"  {i:2d}. {q}")
    print("=" * 70)


def test_intent_detection(phrase: str):
    """Testa a detecção de intenção de compra em uma frase."""
    print(f"\n🧪 TESTE DE INTENÇÃO: \"{phrase}\"")
    print("-" * 70)

    intent = extract_buyer_intent(phrase)
    if not intent:
        print("❌ Nenhuma intenção de compra detectada")
        return

    print(f"✅ Intenção detectada!")
    print(f"   Produto bruto: {intent['raw_product']}")
    print(f"   Produto limpo: {intent['product_name']}")
    print(f"   Confiança: {intent['intent_confidence']*100:.0f}%")

    # Tentar match no catálogo
    match = match_real_catalog(intent['product_name'])
    if match:
        print(f"\n🎯 MATCH NO CATÁLOGO:")
        print(f"   Título: {match['title']}")
        print(f"   Preço: R$ {match['price']:,.2f}")
        print(f"   Link: {match['link']}")
        print(f"   Tracking: {match['tracking_code']}")
        print(f"   Score: {match['score']}")

        # Gerar resposta
        tracking_id = load_affiliate_tracking_id()
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], tracking_id
        )
        reply = format_x_reply("usuario_teste", offer_title, affiliate_link, 1)
        print(f"\n💬 Resposta formatada ({len(reply)} chars):")
        print(f"   {reply}")
        print(f"\n🐦 Link para postar no X:")
        print(f"   {build_x_web_intent_url(reply, '1234567890')}")
    else:
        print(f"\n⚠️ Produto NÃO encontrado no catálogo comissionado")
        print(f"   (Seria gerado link de busca genérico no ML)")


async def run_real_search(max_tweets: int = 20, auto_reply: bool = False):
    """Executa busca real no X e processa resultados."""
    print(f"\n🚀 BUSCA REAL NO X (Twitter)")
    print(f"   Max tweets: {max_tweets}")
    print(f"   Auto-reply: {'SIM' if auto_reply else 'NÃO (apenas simulação)'}")
    print("=" * 70)

    # Verificar se tem bearer token
    import os
    cfg_path = Path(__file__).parent.parent / "data" / "mercadolivre" / "affiliate_config.json"
    bearer_token = None
    if cfg_path.exists():
        with open(cfg_path) as f:
            cfg = json.load(f)
            bearer_token = cfg.get("x_bearer_token") or os.getenv("X_BEARER_TOKEN")

    if not bearer_token:
        print("⚠️ X_BEARER_TOKEN não configurado!")
        print("   Configure no affiliate_config.json ou variável de ambiente X_BEARER_TOKEN")
        print("   Obtenha em: https://developer.twitter.com/en/portal/dashboard")
        return

    print(f"✅ Bearer token configurado (inicia com: {bearer_token[:20]}...)")
    print()

    # Buscar tweets reais
    print("🔍 Buscando tweets recentes com intenção de compra...")
    real_tweets = await search_x_buyer_intents_real(
        max_tweets_per_query=5,
        max_total_tweets=max_tweets
    )

    if not real_tweets:
        print("❌ Nenhum tweet com intenção de compra + match no catálogo encontrado")
        print("   Tente aumentar max_tweets ou verificar se há tweets recentes sobre seus produtos")
        return

    print(f"\n✅ {len(real_tweets)} tweets encontrados com intenção + match no catálogo:\n")

    for i, tweet in enumerate(real_tweets, 1):
        print(f"  {i}. @{tweet['author']} ({tweet['author_name']})")
        print(f"     Tweet ID: {tweet['tweet_id']}")
        print(f"     Texto: {tweet['text'][:100]}...")
        print(f"     Query: {tweet['query_used']}")
        print(f"     Métricas: {tweet['public_metrics']}")
        print()

        # Processar intenção
        intent = extract_buyer_intent(tweet['text'])
        if intent:
            match = match_real_catalog(intent['product_name'])
            if match:
                tracking_id = load_affiliate_tracking_id()
                affiliate_link, tracking_code, offer_title = generate_affiliate_link(
                    intent['product_name'], tracking_id
                )
                reply = format_x_reply(tweet['author'], offer_title, affiliate_link, 1)

                print(f"     🎯 Produto: {offer_title}")
                print(f"     🔗 Link afiliado: {affiliate_link}")
                print(f"     📌 Tracking: {tracking_code}")
                print(f"     💬 Resposta: {reply}")

                if auto_reply:
                    print(f"     🚀 Postando resposta no X...")
                    result = await post_to_x(tweet['tweet_id'], reply)
                    print(f"     Status: {result.get('status')}")
                    if result.get('status') == 'published':
                        print(f"     ✅ PUBLICADO! Tweet ID: {result.get('published_tweet_id')}")
                        print(f"     🔗 Ver no X: https://x.com/SEU_USUARIO_X/status/{result.get('published_tweet_id')}")
                    elif result.get('intent_url'):
                        print(f"     📋 Pronto para postar (1 clique): {result.get('intent_url')}")
                else:
                    print(f"     📋 Link para postar (1 clique): {build_x_web_intent_url(reply, tweet['tweet_id'])}")
                print()


async def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1]

    if cmd == "catalog":
        show_catalog_summary()

    elif cmd == "queries":
        show_search_queries()

    elif cmd == "test":
        phrase = sys.argv[2] if len(sys.argv) > 2 else "alguém sabe onde comprar um tênis fila para corrida?"
        test_intent_detection(phrase)

    elif cmd == "search":
        max_tweets = 20
        auto_reply = False

        # Parse argumentos
        for arg in sys.argv[2:]:
            if arg.startswith("--max="):
                max_tweets = int(arg.split("=")[1])
            elif arg == "--reply":
                auto_reply = True
            elif arg == "--help":
                print("Uso: python3 scripts/x_real_search.py search [--max=N] [--reply]")
                return

        await run_real_search(max_tweets, auto_reply)

    else:
        print(f"Comando desconhecido: {cmd}")
        print(__doc__)


if __name__ == "__main__":
    asyncio.run(main())