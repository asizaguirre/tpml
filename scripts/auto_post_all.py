#!/usr/bin/env python3
"""
Abre todos os links de Web Intent no navegador automaticamente.
O usuário só precisa clicar "Publicar" em cada aba.
"""

import subprocess
import time
import sys
from pathlib import Path

# Adicionar path do projeto
sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.x_free_responder import (
    load_catalog, extract_buyer_intent, match_catalog, generate_affiliate_link,
    format_x_reply, build_x_web_intent_url
)

SAMPLE_TWEETS = [
    {"id": "18500000001", "author": "joao_silva", "text": "Alguém sabe onde comprar tênis Fila para corrida? Preciso de um bom custo-benefício"},
    {"id": "18500000002", "author": "maria_costa", "text": "Onde comprar ventilador ventisol turbo 30cm? O meu quebrou e tá muito calor"},
    {"id": "18500000003", "author": "pedro_oliveira", "text": "Quero comprar cadeira gamer python fly, alguém tem link?"},
    {"id": "18500000004", "author": "ana_souza", "text": "Preciso comprar creatina dark lab 1kg, qual o melhor preço?"},
    {"id": "18500000005", "author": "lucas_ferreira", "text": "Alguém me indica onde comprar sandália infantil kimimo pro verão?"},
    {"id": "18500000006", "author": "carla_mendes", "text": "Onde comprar cafeteira italiana carneiri? Quero fazer café em casa"},
    {"id": "18500000007", "author": "roberto_lima", "text": "Quero comprar iphone 15 pro max, alguém tem link confiável?"},
    {"id": "18500000008", "author": "fernanda_alves", "text": "Onde comprar jogo de lençol 400 fios queen? Promoção boa"},
    {"id": "18500000009", "author": "ricardo_santos", "text": "Alguém sabe onde comprar ar condicionado midea 9000 btus?"},
    {"id": "18500000010", "author": "juliana_rocha", "text": "Preciso de varal de luzes festa 30m para o natal, onde acho?"},
]

def generate_intent_url(tweet: dict) -> str:
    """Gera URL de Web Intent para um tweet."""
    intent = extract_buyer_intent(tweet["text"])
    if not intent:
        return None

    match = match_catalog(intent['product_name'])
    if match:
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], match, for_x=True
        )
    else:
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], for_x=True
        )

    reply = format_x_reply(tweet["author"], offer_title, affiliate_link, 1)
    return build_x_web_intent_url(reply, tweet["id"])

def open_in_browser(url: str):
    """Abre URL no navegador padrão."""
    try:
        # Linux
        subprocess.run(["xdg-open", url], check=True)
    except:
        try:
            # macOS
            subprocess.run(["open", url], check=True)
        except:
            try:
                # Windows
                subprocess.run(["start", url], shell=True, check=True)
            except:
                print(f"  ⚠️  Não conseguiu abrir automaticamente: {url[:80]}...")

def main():
    print("🚀 ABRINDO 10 LINKS DE POSTAGEM NO NAVEGADOR")
    print("=" * 60)
    print("Cada aba abre no X com a resposta pronta.")
    print("Você só clica 'Publicar' em cada uma.\n")

    urls = []
    for tweet in SAMPLE_TWEETS:
        url = generate_intent_url(tweet)
        if url:
            urls.append((tweet["author"], tweet["id"], url))
            intent = extract_buyer_intent(tweet["text"])
            match = match_catalog(intent['product_name']) if intent else None
            product = match['title'][:50] + "..." if match else "Busca comissionada"
            print(f"  @{tweet['author']}: {product}")

    print(f"\n📂 Abrindo {len(urls)} abas no navegador...")
    print("   (pode demorar alguns segundos)\n")

    for i, (author, tweet_id, url) in enumerate(urls, 1):
        print(f"  [{i}/10] Abrindo @{author}...")
        open_in_browser(url)
        time.sleep(0.5)  # Pequeno delay para não travar

    print("\n✅ TODAS AS ABAS ABERTAS!")
    print("   Vá no navegador → clique 'Publicar' em cada aba → PRONTO!")
    print("\n📋 Links também salvos em: intents_auto_post.txt")

    # Salvar arquivo com links
    with open("intents_auto_post.txt", "w", encoding="utf-8") as f:
        for author, tweet_id, url in urls:
            f.write(f"@{author} (tweet: {tweet_id})\n")
            f.write(f"{url}\n\n")

if __name__ == "__main__":
    main()