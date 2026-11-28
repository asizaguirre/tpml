#!/usr/bin/env python3
"""
X Free Responder - Responde intenções de compra no X usando APENAS catálogo local
Sem custos de API X Search - você fornece o tweet/autor, ele responde com seu link afiliado.

Uso:
  python3 scripts/x_free_responder.py test "onde comprar tenis fila" --author usuario
  python3 scripts/x_free_responder.py respond --tweet-id 1234567890 --author usuario --text "onde comprar tenis fila"
  python3 scripts/x_free_responder.py interactive
  python3 scripts/x_free_responder.py catalog
"""

import os
import sys
import json
import re
import logging
import base64
import hmac
import hashlib
import time
import secrets
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

# Carregar .env
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

# Adicionar path do projeto
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configuração
LOG_DIR = Path.home() / "workspace_trafego_pago" / "logs"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "x_free_responder.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("x_free_responder")

# ==================== CATÁLOGO LOCAL (34 produtos verificados) ====================
# Carregado do real_catalog.json
CATALOG_PATH = Path(__file__).parent.parent / "data" / "mercadolivre" / "real_catalog.json"

def load_catalog() -> List[Dict[str, Any]]:
    """Carrega catálogo verificado local."""
    if CATALOG_PATH.exists():
        with open(CATALOG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            # Filtrar apenas verificados e ativos
            return [item for item in data if item.get("verified") and item.get("status", "active") == "active"]
    return []

CATALOG = load_catalog()
logger.info(f"Catálogo carregado: {len(CATALOG)} produtos verificados")

# Configurações de afiliado
ML_MATT_TOOL = "SEU_MATT_TOOL"
ML_MATT_WORD = "SEU_MATT_WORD"
DEFAULT_TRACKING_ID = "SEU_TRACKING_ID"

# ==================== DETECÇÃO DE INTENÇÃO (OFFLINE) ====================
BUYER_INTENT_PATTERNS = [
    r"(?:onde\s+(?:eu\s+)?(?:posso\s+)?(?:comprar|compro|acho|encontro|consigo))\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+sabe\s+onde\s+(?:eu\s+)?(?:compro|comprar|acho|encontro|consigo))\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+(?:me\s+)?(?:indica|recomenda)\s+(?:onde\s+comprar\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:indica[çc][aã]o|recomenda[çc][aã]o)\s+de\s+(?:onde\s+comprar\s+)?(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:link\s+(?:de\s+compra\s+)?(?:d[eo]\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+tem\s+(?:o\s+)?link\s+(?:d[eo]\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:onde\s+(?:que\s+)?vende\s+(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:quero\s+comprar|t[oô]\s+querendo\s+comprar)\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:preciso\s+(?:comprar|de)|precisando\s+(?:comprar|de))\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:qual\s+)(?P<product>[^?.!,\n]+?)\s+(?:comprar|vale\s+a\s+pena\s+comprar)"
]

CLEANUP_WORDS = [
    r"\bbom\s+e\s+barato\b", r"\bboa\s+e\s+barata\b", r"\bbarato\b", r"\bbarata\b",
    r"\bbom\b", r"\bboa\b",
    r"\bconfi[aá]vel\b", r"\boriginal\b", r"\bhoje\b", r"\bagora\b", r"\bpor\s+favor\b",
    r"\bpfv\b", r"\bpor\s+aqui\b", r"\bno\s+brasil\b", r"\bem\s+conta\b", r"\bna\s+internet\b",
    r"\balgu[eé]m\b", r"\bgalera\b", r"\bgente\b", r"\bme\s+ajuda\b", r"\bpor\s+acaso\b",
    r"\bum[a]?\b", r"\bdigital\b", r"\bpromo[cç][aã]o\b", r"\bmelhor\b", r"\bpre[cç]o\b",
    r"\bvale\s+a\s+pena\b", r"\btop\b", r"\bshow\b", r"\bqualidade\b"
]

def clean_product_term(raw_term: str) -> str:
    """Limpa o termo do produto."""
    term = raw_term.strip()
    term = re.sub(r"^[\s\"'«»“”‘’]+|[\s\"'«»“”‘’]+$", "", term)
    term = re.sub(r"^(?:d[eoa]s?|um[a]?s?|o|a|os|as)\s+", "", term, flags=re.IGNORECASE)
    for cw in CLEANUP_WORDS:
        term = re.sub(cw, "", term, flags=re.IGNORECASE)
    term = re.sub(r"^(?:d[eoa]s?|um[a]?s?|o|a|os|as)\s+", "", term, flags=re.IGNORECASE)
    term = re.sub(r"\s+", " ", term).strip()
    return term

def extract_buyer_intent(text: str) -> Optional[Dict[str, Any]]:
    """Detecta intenção de compra no texto."""
    text_clean = text.strip()
    for pattern in BUYER_INTENT_PATTERNS:
        match = re.search(pattern, text_clean, re.IGNORECASE)
        if match:
            raw_product = match.group("product")
            cleaned_product = clean_product_term(raw_product)
            if len(cleaned_product) >= 2:
                return {
                    "has_intent": True,
                    "matched_pattern": pattern,
                    "raw_product": raw_product.strip(),
                    "product_name": cleaned_product,
                    "intent_confidence": 0.92
                }
    return None

# ==================== MATCH NO CATÁLOGO ====================
MIN_MATCH_SCORE = 20  # Threshold mínimo para considerar match válido

def match_catalog(product_name: str) -> Optional[Dict[str, Any]]:
    """Encontra produto no catálogo local por keywords."""
    name_lower = product_name.lower().strip()
    best_match = None
    best_score = 0

    for item in CATALOG:
        # final_url = storefront com ref longo | url = meli.la short
        full_link = item.get("final_url") or item.get("url") or item.get("link", "")
        short_link = item.get("url") or item.get("link", "")  # meli.la short
        if not (full_link.startswith("https://meli.la/") or "social/SEU_TRACKING_ID" in full_link):
            continue

        keywords = item.get("keywords", [])
        score = 0

        for kw in keywords:
            kw_lower = kw.lower()
            pattern = rf"\b{re.escape(kw_lower)}\b"
            if re.search(pattern, name_lower):
                score += len(kw_lower.split()) * 10 + len(kw_lower)

        if score > best_score:
            best_score = score
            best_match = {
                "id": item["id"],
                "title": item["title"],
                "link": full_link,           # Link completo (storefront ou meli.la)
                "short_link": short_link,    # meli.la short URL (para X)
                "price": item.get("price", 0.0),
                "image_url": item.get("image_url", ""),
                "tracking_code": item.get("tracking_code") or f"ml_x_SEU_MATT_WORD_{item.get('id', 'prod')}",
                "score": score,
                "keywords": keywords
            }

    if best_score >= MIN_MATCH_SCORE:
        return best_match
    return None

def generate_affiliate_link(product_name: str, matched_product: Optional[Dict] = None, for_x: bool = False) -> Tuple[str, str, str]:
    """Gera link afiliado garantido.

    Args:
        for_x: Se True, prefere meli.la short URL (para caber no limite de 280 chars do X)
    """
    if matched_product:
        link = matched_product["link"]
        # Para X, preferir meli.la short URL se disponível
        if for_x:
            short_url = matched_product.get("short_link") or matched_product.get("url") or matched_product.get("link", "")
            if short_url.startswith("https://meli.la/"):
                link = short_url
        return link, matched_product["tracking_code"], matched_product["title"]

    # Fallback: link de busca comissionado
    clean_query = urllib.parse.quote_plus(product_name.strip())
    affiliate_link = f"https://lista.mercadolivre.com.br/{clean_query}?matt_tool=SEU_MATT_TOOL&matt_word=SEU_MATT_WORD"
    tracking_code = f"ml_x_SEU_MATT_WORD_{re.sub(r'[^a-zA-Z0-9]', '_', product_name)[:20]}"
    title = product_name.title()
    return affiliate_link, tracking_code, title

# ==================== FORMATAÇÃO DE RESPOSTA ====================
def format_x_reply(author: str, product_name: str, affiliate_link: str, style: int = 1) -> str:
    """Gera resposta para X (< 280 chars)."""
    mention = f"@{author.lstrip('@')}"
    prod = product_name.strip().title()
    if len(prod) > 40:
        prod = prod[:37] + "..."

    templates = [
        f"Opa {mention}! Dá uma olhada nessa opção de {prod} no Mercado Livre com entrega rápida e compra segura: {affiliate_link} 🚀",
        f"Fala {mention}! Vi que você procura {prod}. No Mercado Livre tá com ótimas avaliações e bom preço: {affiliate_link} Dá uma conferida!",
        f"{mention} Encontrei essa recomendação de {prod} no Mercado Livre com ótimo custo-benefício: {affiliate_link} Vale a pena dar uma olhada! ✨",
        f"{mention} Dá uma olhada nessa seleção de {prod} no Mercado Livre com frete rápido: {affiliate_link} Espero que ajude!"
    ]

    reply = templates[(style - 1) % len(templates)]
    if len(reply) > 280:
        reply = f"Opa {mention}! Encontrei {prod} no Mercado Livre: {affiliate_link}"
    return reply

def build_x_web_intent_url(reply_text: str, in_reply_to_tweet_id: Optional[str] = None) -> str:
    """Link para postar no X com 1 clique (Web Intent)."""
    base = "https://x.com/intent/tweet?text=" + urllib.parse.quote(reply_text)
    if in_reply_to_tweet_id and str(in_reply_to_tweet_id).isdigit() and len(str(in_reply_to_tweet_id)) > 8:
        base += f"&in_reply_to={in_reply_to_tweet_id}"
    return base

# ==================== POSTAGEM NO X (OAUTH 1.0a) ====================
def build_oauth1_header(
    method: str,
    url: str,
    consumer_key: str,
    consumer_secret: str,
    access_token: str,
    access_token_secret: str
) -> str:
    """Header OAuth 1.0a para API do X."""
    oauth_params = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": access_token,
        "oauth_version": "1.0"
    }
    encoded_params = sorted([(urllib.parse.quote(k, safe=""), urllib.parse.quote(v, safe="")) for k, v in oauth_params.items()])
    param_str = "&".join(f"{k}={v}" for k, v in encoded_params)
    base_str = f"{method.upper()}&{urllib.parse.quote(url, safe='')}&{urllib.parse.quote(param_str, safe='')}"
    signing_key = f"{urllib.parse.quote(consumer_secret, safe='')}&{urllib.parse.quote(access_token_secret, safe='')}"
    sig = base64.b64encode(hmac.new(signing_key.encode("utf-8"), base_str.encode("utf-8"), hashlib.sha1).digest()).decode("utf-8")
    oauth_params["oauth_signature"] = sig
    header = "OAuth " + ", ".join([f'{urllib.parse.quote(k, safe="")}="{urllib.parse.quote(v, safe="")}"' for k, v in sorted(oauth_params.items())])
    return header

async def post_to_x_oauth1(tweet_id: str, reply_text: str) -> Dict[str, Any]:
    """Publica resposta no X via OAuth 1.0a (grátis - não gasta créditos de search)."""
    import httpx

    consumer_key = os.getenv("X_CONSUMER_KEY") or os.getenv("X_API_KEY")
    consumer_secret = os.getenv("X_CONSUMER_SECRET") or os.getenv("X_API_SECRET")
    access_token = os.getenv("X_ACCESS_TOKEN")
    access_token_secret = os.getenv("X_ACCESS_TOKEN_SECRET")

    if not all([consumer_key, consumer_secret, access_token, access_token_secret]):
        return {
            "status": "missing_credentials",
            "error": "Credenciais OAuth 1.0a incompletas",
            "intent_url": build_x_web_intent_url(reply_text, tweet_id)
        }

    endpoint = "https://api.twitter.com/2/tweets"
    payload = {"text": reply_text}
    if tweet_id and tweet_id.isdigit():
        payload["reply"] = {"in_reply_to_tweet_id": tweet_id}

    try:
        auth_header = build_oauth1_header("POST", endpoint, consumer_key, consumer_secret, access_token, access_token_secret)
        headers = {
            "Authorization": auth_header,
            "Content-Type": "application/json"
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(endpoint, json=payload, headers=headers)
            if res.status_code in (200, 201):
                data = res.json()
                published_id = data.get("data", {}).get("id")
                logger.info(f"Tweet publicado via OAuth 1.0a: {published_id}")
                return {
                    "status": "published",
                    "published_tweet_id": published_id,
                    "reply_text": reply_text,
                    "x_url": f"https://x.com/SEU_USUARIO_X/status/{published_id}" if published_id else None,
                    "mode": "oauth1_user"
                }
            else:
                logger.error(f"Erro OAuth 1.0a: {res.status_code} - {res.text}")
                return {
                    "status": "api_error",
                    "status_code": res.status_code,
                    "error": res.text,
                    "intent_url": build_x_web_intent_url(reply_text, tweet_id),
                    "mode": "oauth1_user"
                }
    except Exception as e:
        logger.error(f"Exceção OAuth 1.0a: {e}")
        return {
            "status": "error",
            "error": str(e),
            "intent_url": build_x_web_intent_url(reply_text, tweet_id),
            "mode": "oauth1_user"
        }

# ==================== PERSISTÊNCIA (BANCO) ====================
def save_to_database(result: Dict[str, Any], db_path: str = None):
    """Salva no banco via FastAPI (requer API rodando)."""
    import urllib.request

    FASTAPI_URL = os.getenv("FASTAPI_BASE_URL", "http://localhost:8000")
    API_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")

    # Prepara payload para /v1/social/x/process-intent
    payload = {
        "tweet_id": result.get("tweet_id", f"manual_{int(time.time())}"),
        "author": result.get("author", "usuario_manual"),
        "text": result.get("original_text", ""),
        "auto_reply": False,
        "style": 1
    }

    url = f"{FASTAPI_URL}/v1/social/x/process-intent"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        logger.warning(f"Não salvou no banco (FastAPI pode estar parado): {e}")
        return None

# ==================== COMANDOS ====================
def show_catalog():
    """Mostra catálogo disponível."""
    print(f"\n📦 CATÁLOGO AFILIADO VERIFICADO ({len(CATALOG)} produtos)")
    print("=" * 80)
    for i, item in enumerate(CATALOG, 1):
        title = item.get("title", "Sem título")[:60]
        price = item.get("price", 0)
        kw_count = len(item.get("keywords", []))
        link = item.get("url") or item.get("link", "")
        tracking = item.get("tracking_code", "N/A")
        print(f"  {i:2d}. {title}...")
        print(f"       💰 R$ {price:,.2f} | 🔑 {kw_count} keywords | 📌 {tracking}")
        print(f"       🔗 {link}")
    print("=" * 80)

def test_intent(phrase: str, author: str = "usuario_teste"):
    """Testa detecção e match."""
    print(f"\n🧪 TESTE: \"{phrase}\" (Autor: @{author})")
    print("-" * 60)

    intent = extract_buyer_intent(phrase)
    if not intent:
        print("❌ Nenhuma intenção de compra detectada")
        return

    print(f"✅ Intenção detectada!")
    print(f"   Produto bruto: {intent['raw_product']}")
    print(f"   Produto limpo: {intent['product_name']}")
    print(f"   Confiança: {intent['intent_confidence']*100:.0f}%")

    match = match_catalog(intent['product_name'])
    if match:
        print(f"\n🎯 MATCH NO CATÁLOGO (score: {match['score']}):")
        print(f"   📦 {match['title']}")
        print(f"   💰 R$ {match['price']:,.2f}")
        print(f"   🔗 {match['link']}")
        print(f"   📌 {match['tracking_code']}")

        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], match, for_x=True
        )
    else:
        print(f"\n⚠️  Sem match exato - gerando link de busca comissionado")
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], for_x=True
        )

    reply = format_x_reply(author, offer_title, affiliate_link, 1)
    intent_url = build_x_web_intent_url(reply, "1234567890")

    print(f"\n💬 Resposta ({len(reply)} chars):")
    print(f"   {reply}")
    print(f"\n📌 Tracking: {tracking_code}")
    print(f"\n🐦 Postar no X (1 clique):")
    print(f"   {intent_url}")

    return {
        "intent": intent,
        "match": match,
        "affiliate_link": affiliate_link,
        "tracking_code": tracking_code,
        "offer_title": offer_title,
        "reply": reply,
        "intent_url": intent_url
    }

async def respond_to_tweet(tweet_id: str, author: str, text: str, auto_post: bool = False):
    """Processa e responde a um tweet específico."""
    print(f"\n🚀 PROCESSANDO TWEET")
    print(f"   ID: {tweet_id}")
    print(f"   Autor: @{author}")
    print(f"   Texto: {text[:80]}...")
    print("-" * 60)

    # 1. Detectar intenção
    intent = extract_buyer_intent(text)
    if not intent:
        print("❌ Nenhuma intenção de compra detectada")
        return {"success": False, "error": "no_intent"}

    print(f"✅ Intenção: {intent['product_name']}")

    # 2. Match no catálogo
    match = match_catalog(intent['product_name'])
    if match:
        print(f"🎯 Match: {match['title']} (score: {match['score']})")
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], match, for_x=True
        )
        from_catalog = True
    else:
        print(f"⚠️  Sem match - link de busca comissionado")
        affiliate_link, tracking_code, offer_title = generate_affiliate_link(
            intent['product_name'], for_x=True
        )
        from_catalog = False

    # 3. Formatar resposta
    reply = format_x_reply(author, offer_title, affiliate_link, 1)
    intent_url = build_x_web_intent_url(reply, tweet_id)

    print(f"\n📦 Produto: {offer_title}")
    print(f"🔗 Link: {affiliate_link}")
    print(f"📌 Tracking: {tracking_code}")
    print(f"\n💬 Resposta ({len(reply)} chars):")
    print(f"   {reply}")
    print(f"\n🐦 Link para postar: {intent_url}")

    result = {
        "success": True,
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
        "intent_url": intent_url
    }

    # 4. Postar no X (se solicitado)
    if auto_post:
        print(f"\n🚀 Publicando no X via OAuth 1.0a...")
        x_result = await post_to_x_oauth1(tweet_id, reply)
        result["x_result"] = x_result
        print(f"   Status: {x_result.get('status')}")
        if x_result.get("status") == "published":
            print(f"   ✅ PUBLICADO! https://x.com/SEU_USUARIO_X/status/{x_result['published_tweet_id']}")
        elif x_result.get("intent_url"):
            print(f"   📋 Pronto para postar manualmente: {x_result['intent_url']}")

    # 5. Salvar no banco
    print(f"\n💾 Salvando no banco...")
    save_to_database(result)

    return result

async def interactive_mode():
    """Modo interativo para responder tweets."""
    print("\n" + "=" * 60)
    print("🤖 X FREE RESPONDER - Modo Interativo")
    print("=" * 60)
    print("Digite 'sair' para encerrar\n")

    while True:
        try:
            print("-" * 40)
            tweet_id = input("📝 Tweet ID (ou 'teste' para simular): ").strip()
            if tweet_id.lower() in ['sair', 'exit', 'quit', 'q']:
                break

            author = input("👤 Autor (sem @): ").strip().lstrip('@')
            if author.lower() in ['sair', 'exit', 'quit', 'q']:
                break

            text = input("💬 Texto do tweet: ").strip()
            if text.lower() in ['sair', 'exit', 'quit', 'q']:
                break

            if tweet_id.lower() == 'teste':
                tweet_id = f"test_{int(time.time())}"

            auto_post = input("🚀 Publicar no X? (s/N): ").strip().lower() == 's'

            await respond_to_tweet(tweet_id, author, text, auto_post)
            print("\n✅ Pronto! Pressione Enter para continuar...")
            input()

        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"❌ Erro: {e}")

    print("\n👋 Encerrado!")

async def main():
    import argparse

    parser = argparse.ArgumentParser(description="X Free Responder - Respostas afiliadas sem custo de API")
    subparsers = parser.add_subparsers(dest="command", help="Comandos")

    # catalog
    subparsers.add_parser("catalog", help="Mostra catálogo de produtos afiliados")

    # test
    test_parser = subparsers.add_parser("test", help="Testa detecção de intenção")
    test_parser.add_argument("phrase", help="Frase para testar")
    test_parser.add_argument("--author", default="usuario_teste", help="Autor do tweet")

    # respond
    respond_parser = subparsers.add_parser("respond", help="Responde a um tweet específico")
    respond_parser.add_argument("--tweet-id", required=True, help="ID do tweet")
    respond_parser.add_argument("--author", required=True, help="Autor do tweet")
    respond_parser.add_argument("--text", required=True, help="Texto do tweet")
    respond_parser.add_argument("--post", action="store_true", help="Publicar no X (OAuth 1.0a)")

    # interactive
    subparsers.add_parser("interactive", help="Modo interativo")

    args = parser.parse_args()

    if args.command == "catalog":
        show_catalog()

    elif args.command == "test":
        test_intent(args.phrase, args.author)

    elif args.command == "respond":
        await respond_to_tweet(args.tweet_id, args.author, args.text, args.post)

    elif args.command == "interactive":
        await interactive_mode()

    else:
        parser.print_help()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())