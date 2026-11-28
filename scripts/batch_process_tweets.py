#!/usr/bin/env python3
"""
Batch Process Tweets - Processa múltiplos tweets de um arquivo JSON
Salva respostas afiliadas no banco e gera arquivo de intenções Web Intent para postagem manual.

Uso:
  python3 scripts/batch_process_tweets.py tweets.json --output intents.csv
  python3 scripts/batch_process_tweets.py tweets.json --post-via-api  # (requer permissão OAuth 1.0a)
"""

import json
import sys
import asyncio
import argparse
from pathlib import Path
from datetime import datetime

# Importar do x_free_responder
sys.path.insert(0, str(Path(__file__).parent))
from x_free_responder import (
    load_catalog, extract_buyer_intent, match_catalog, generate_affiliate_link,
    format_x_reply, build_x_web_intent_url, save_to_database, MIN_MATCH_SCORE
)

async def process_tweet(tweet: Dict[str, Any], auto_post: bool = False) -> Dict[str, Any]:
    """Processa um tweet individual."""
    tweet_id = tweet.get("id") or tweet.get("tweet_id") or f"batch_{int(datetime.now().timestamp())}"
    author = tweet.get("author") or tweet.get("username") or "usuario_desconhecido"
    text = tweet.get("text") or tweet.get("content") or ""

    # Detectar intenção
    intent = extract_buyer_intent(text)
    if not intent:
        return {
            "tweet_id": tweet_id,
            "author": author,
            "original_text": text,
            "success": False,
            "error": "no_intent_detected"
        }

    # Match no catálogo
    match = match_catalog(intent['product_name'])
    if match:
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], match
        )
        from_catalog = True
    else:
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name']
        )
        from_catalog = False

    # Formatar resposta
    reply = format_x_reply(author, offer_title, affiliate_link, 1)
    intent_url = build_x_web_intent_url(reply, tweet_id)

    result = {
        "tweet_id": tweet_id,
        "author": author,
        "original_text": text,
        "intent": intent,
        "match": match,
        "from_catalog": from_catalog,
        "offer_title": offer_title,
        "affiliate_link": affiliate_link,
        "tracking_code": tracking_code,
        "reply": reply,
        "intent_url": intent_url,
        "success": True,
        "processed_at": datetime.now().isoformat()
    }

    # Salvar no banco
    save_to_database(result)

    return result

async def main():
    parser = argparse.ArgumentParser(description="Batch process tweets for affiliate responses")
    parser.add_argument("input_file", help="Arquivo JSON com tweets (array de objetos com id, author, text)")
    parser.add_argument("--output", "-o", help="Arquivo CSV de saída com intents Web Intent")
    parser.add_argument("--post-via-api", action="store_true", help="Tentar postar via OAuth 1.0a (requer permissão no X)")
    parser.add_argument("--limit", type=int, help="Limitar número de tweets processados")
    parser.add_argument("--dry-run", action="store_true", help="Não salva no banco, só mostra resultado")

    args = parser.parse_args()

    input_path = Path(args.input_file)
    if not input_path.exists():
        print(f"❌ Arquivo não encontrado: {input_path}")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        tweets = json.load(f)

    if not isinstance(tweets, list):
        print("❌ JSON deve ser um array de objetos")
        sys.exit(1)

    if args.limit:
        tweets = tweets[:args.limit]

    print(f"📥 Processando {len(tweets)} tweets...")
    print(f"📦 Catálogo: {len(load_catalog())} produtos")
    print("-" * 60)

    results = []
    success_count = 0
    catalog_matches = 0
    fallback_count = 0

    for i, tweet in enumerate(tweets, 1):
        if args.dry_run:
            # Simular sem salvar
            tweet_id = tweet.get("id") or tweet.get("tweet_id") or f"dry_{i}"
            author = tweet.get("author") or tweet.get("username") or "usuario"
            text = tweet.get("text") or tweet.get("content") or ""
            intent = extract_buyer_intent(text)
            if not intent:
                print(f"  {i}. ❌ {author}: {text[:60]}... -> SEM INTENÇÃO")
                continue
            match = match_catalog(intent['product_name'])
            if match:
                catalog_matches += 1
                print(f"  {i}. ✅ {author}: {intent['product_name']} -> CATÁLOGO: {match['title'][:50]}... (score: {match['score']})")
            else:
                fallback_count += 1
                print(f"  {i}. ⚠️  {author}: {intent['product_name']} -> FALLBACK busca comissionada")
            success_count += 1
            continue

        result = await process_tweet(tweet, args.post_via_api)
        results.append(result)

        if result["success"]:
            success_count += 1
            if result["from_catalog"]:
                catalog_matches += 1
                print(f"  {i}. ✅ @{result['author']}: {result['intent']['product_name']} -> CATÁLOGO (score: {result['match']['score']})")
            else:
                fallback_count += 1
                print(f"  {i}. ⚠️  @{result['author']}: {result['intent']['product_name']} -> FALLBACK")
        else:
            print(f"  {i}. ❌ @{result['author']}: {result['error']}")

    print("-" * 60)
    print(f"📊 Resumo: {success_count} com intenção / {catalog_matches} catálogo / {fallback_count} fallback")

    # Gerar CSV de intents
    if args.output and results:
        import csv
        with open(args.output, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["tweet_id", "author", "original_text", "product_detected",
                           "offer_title", "affiliate_link", "tracking_code", "reply_text", "intent_url", "from_catalog"])
            for r in results:
                if r["success"]:
                    writer.writerow([
                        r["tweet_id"], r["author"], r["original_text"][:200],
                        r["intent"]["product_name"], r["offer_title"],
                        r["affiliate_link"], r["tracking_code"],
                        r["reply"], r["intent_url"], r["from_catalog"]
                    ])
        print(f"📄 CSV salvo: {args.output}")

    # Gerar arquivo de intents para postagem manual rápida
    intent_file = args.output.replace(".csv", "_intents.txt") if args.output else "intents_post.txt"
    with open(intent_file, "w", encoding="utf-8") as f:
        for r in results:
            if r["success"]:
                f.write(f"=== @{r['author']} (tweet: {r['tweet_id']}) ===\n")
                f.write(f"Produto: {r['offer_title']}\n")
                f.write(f"Link: {r['affiliate_link']}\n")
                f.write(f"Tracking: {r['tracking_code']}\n")
                f.write(f"Resposta: {r['reply']}\n")
                f.write(f"Postar: {r['intent_url']}\n\n")
    print(f"📝 Intents para postagem manual: {intent_file}")

if __name__ == "__main__":
    asyncio.run(main())