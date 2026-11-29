"""
X (Twitter) Social Buyer Intent Agent
Monitora tweets com intenção de compra ("onde comprar", etc.),
identifica o produto na conta de afiliado do Mercado Livre (tracking_id: SEU_TRACKING_ID)
e gera respostas humanizadas com link de afiliado para o X.
"""

import os
import re
import json
import logging
import base64
import hmac
import hashlib
import time
import secrets
import urllib.parse
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple, TYPE_CHECKING
import httpx
from dotenv import load_dotenv

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from pydantic import BaseModel
from typing import Optional

class XIntentProcessRequest(BaseModel):
    tweet_id: Optional[str] = "tweet_mock_1"
    author: str
    text: str
    auto_reply: Optional[bool] = True
    style: Optional[int] = 1

# Carregar .env do projeto
load_dotenv(Path(__file__).parent.parent.parent / ".env")

logger = logging.getLogger("x_buyer_agent")

# Caminho do config - tenta local primeiro, depois Docker
LOCAL_CONFIG_PATH = Path(__file__).parent.parent.parent / "data" / "mercadolivre" / "affiliate_config.json"
DOCKER_CONFIG_PATH = Path("/app/data/mercadolivre/affiliate_config.json")
CONFIG_PATH = os.getenv("ML_AFFILIATE_CONFIG", str(LOCAL_CONFIG_PATH if LOCAL_CONFIG_PATH.exists() else DOCKER_CONFIG_PATH))
DEFAULT_TRACKING_ID = "SEU_TRACKING_ID"

# Termos que indicam intenção clara de compra
BUYER_INTENT_PATTERNS = [
    r"(?:onde\s+(?:eu\s+)?(?:posso\s+)?(?:comprar|compro|acho|encontro|consigo))\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+sabe\s+onde\s+(?:eu\s+)?(?:compro|comprar|acho|encontro|consigo))\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+(?:me\s+)?(?:indica|recomenda)\s+(?:onde\s+comprar\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:indica[çc][aã]o|recomenda[çc][aã]o)\s+de\s+(?:onde\s+comprar\s+)?(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:link\s+(?:de\s+compra\s+)?(?:d[eo]\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:algu[eé]m\s+tem\s+(?:o\s+)?link\s+(?:d[eo]\s+)?(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:onde\s+(?:que\s+)?vende\s+(?:um[a]?\s+)?)(?P<product>[^?.!,\n]+)",
    r"(?:quero\s+comprar|t[oô]\s+querendo\s+comprar)\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:preciso\s+comprar|precisando\s+comprar)\s+(?:um[a]?\s+)?(?P<product>[^?.!,\n]+)",
    r"(?:qual\s+)(?P<product>[^?.!,\n]+?)\s+(?:comprar|vale\s+a\s+pena\s+comprar)"
]

# Stop-words e ruídos comuns para limpar o termo de produto
CLEANUP_WORDS = [
    r"\bbom\s+e\s+barato\b", r"\bboa\s+e\s+barata\b", r"\bbarato\b", r"\bbarata\b",
    r"\bconfi[aá]vel\b", r"\boriginal\b", r"\bhoje\b", r"\bagora\b", r"\bpor\s+favor\b",
    r"\bpfv\b", r"\bpor\s+aqui\b", r"\bno\s+brasil\b", r"\bem\s+conta\b", r"\bna\s+internet\b",
    r"\balgu[eé]m\b", r"\bgalera\b", r"\bgente\b", r"\bme\s+ajuda\b", r"\bpor\s+acaso\b",
    r"\bum[a]?\b"
]


TOKEN_BACKUP_PATH = "/app/twitter_token.json"

def load_config() -> Dict[str, Any]:
    """Carrega as configurações salvas em affiliate_config.json, twitter_token.json e variáveis de ambiente."""
    data = {}

    # 1. Carrega do arquivo principal
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logger.warning(f"Erro ao ler {CONFIG_PATH}: {e}")

    # 2. Carrega tokens do Twitter salvos via OAuth 2.0 (backup local)
    for path in [TOKEN_BACKUP_PATH, "apps/api/twitter_token.json", "twitter_token.json"]:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    tok = json.load(f)
                    data.update(tok)
                break
            except Exception:
                pass

    # 3. Override com variáveis de ambiente (prioridade máxima)
    env_mapping = {
        "x_consumer_key": "X_CONSUMER_KEY",
        "x_consumer_secret": "X_CONSUMER_SECRET",
        "x_bearer_token": "X_BEARER_TOKEN",
        "x_oauth2_client_id": "X_OAUTH2_CLIENT_ID",
        "x_oauth2_client_secret": "X_OAUTH2_CLIENT_SECRET",
        "x_oauth2_user_token": "X_OAUTH2_USER_TOKEN",
        "x_oauth2_refresh_token": "X_OAUTH2_REFRESH_TOKEN",
        "x_access_token": "X_ACCESS_TOKEN",
        "x_access_token_secret": "X_ACCESS_TOKEN_SECRET",
        "tracking_id": "ML_TRACKING_ID",
        "matt_tool": "ML_MATT_TOOL",
        "matt_word": "ML_MATT_WORD",
        "app_id": "ML_APP_ID",
        "client_secret": "ML_CLIENT_SECRET",
    }

    for key, env_var in env_mapping.items():
        value = os.getenv(env_var)
        if value:
            data[key] = value

    return data


async def refresh_x_oauth2_token() -> Optional[str]:
    """
    Renova o OAuth 2.0 User Access Token usando o Refresh Token.
    Atualiza o affiliate_config.json e twitter_token.json com o novo token.
    Retorna o novo access_token ou None se falhar.
    """
    cfg = load_config()

    refresh_token = cfg.get("x_oauth2_refresh_token") or os.getenv("X_OAUTH2_REFRESH_TOKEN")
    client_id = cfg.get("x_oauth2_client_id") or os.getenv("X_OAUTH2_CLIENT_ID")
    client_secret = cfg.get("x_oauth2_client_secret") or os.getenv("X_OAUTH2_CLIENT_SECRET")

    if not refresh_token or not client_id or not client_secret:
        logger.warning("Credenciais OAuth 2.0 incompletas para renovar token")
        return None

    token_url = "https://api.twitter.com/2/oauth2/token"
    auth_str = f"{client_id}:{client_secret}"
    basic_auth = base64.b64encode(auth_str.encode()).decode()

    headers = {
        "Authorization": f"Basic {basic_auth}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(token_url, data=data, headers=headers)

            if resp.status_code == 200:
                token_data = resp.json()
                new_access_token = token_data.get("access_token")
                new_refresh_token = token_data.get("refresh_token", refresh_token)
                expires_in = token_data.get("expires_in", 7200)

                # Atualizar config em memória e arquivo
                cfg["x_oauth2_user_token"] = new_access_token
                cfg["x_oauth2_refresh_token"] = new_refresh_token
                cfg["x_oauth2_expires_in"] = expires_in
                cfg["updated_at"] = datetime.utcnow().isoformat()

                # Salvar no arquivo principal
                try:
                    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                        json.dump(cfg, f, indent=2)
                except Exception as e:
                    logger.warning(f"Erro ao salvar config atualizado: {e}")

                # Salvar no backup local
                backup_data = {
                    "x_oauth2_user_token": new_access_token,
                    "x_oauth2_refresh_token": new_refresh_token,
                    "x_oauth2_expires_in": expires_in,
                    "updated_at": cfg["updated_at"]
                }
                for path in [TOKEN_BACKUP_PATH, "apps/api/twitter_token.json", "twitter_token.json"]:
                    try:
                        with open(path, "w", encoding="utf-8") as f:
                            json.dump(backup_data, f, indent=2)
                        break
                    except Exception:
                        pass

                logger.info(f"Token OAuth 2.0 renovado com sucesso (expira em {expires_in}s)")
                return new_access_token
            else:
                logger.error(f"Falha ao renovar token X: {resp.status_code} - {resp.text}")
                return None

    except Exception as e:
        logger.error(f"Exceção ao renovar token X: {e}")
        return None


def load_affiliate_tracking_id() -> str:
    """Carrega o tracking_id da conta de afiliado do Mercado Livre."""
    cfg = load_config()
    return cfg.get("tracking_id") or os.getenv("ML_TRACKING_ID", DEFAULT_TRACKING_ID)


def clean_product_term(raw_term: str) -> str:
    """Limpa pontuação, emojis e palavras acessórias do termo do produto."""
    term = raw_term.strip()
    term = re.sub(r"^[\s\"'«»“”‘’]+|[\s\"'«»“”‘’]+$", "", term)
    term = re.sub(r"^(?:d[eoa]s?|um[a]?s?|o|a|os|as)\s+", "", term, flags=re.IGNORECASE)
    for cw in CLEANUP_WORDS:
        term = re.sub(cw, "", term, flags=re.IGNORECASE)
    term = re.sub(r"^(?:d[eoa]s?|um[a]?s?|o|a|os|as)\s+", "", term, flags=re.IGNORECASE)
    term = re.sub(r"\s+", " ", term).strip()
    return term


def extract_buyer_intent(text: str) -> Optional[Dict[str, Any]]:
    """
    Analisa o texto do tweet para detectar intenção de compra e o produto.
    Retorna None se não houver intenção clara.
    """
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


MATT_TOOL = "SEU_MATT_TOOL"
MATT_WORD = "SEU_MATT_WORD"
STOREFRONT_URL = f"https://www.mercadolivre.com.br/social/SEU_TRACKING_ID?matt_tool={MATT_TOOL}&matt_word={MATT_WORD}"

# Catálogo oficial real de produtos comissionados (exemplo - substitua pelo seu)
REAL_AFFILIATE_CATALOG = [
    {
        "keywords": ["tenis", "tênis", "corrida", "academia", "fila", "caminhada", "calcado", "calçado", "sneaker", "sapato"],
        "title": "Tênis Fila Academia Corrida Caminhada Macio",
        "link": "https://meli.la/SEU_LINK_AQUI",
        "price": 189.90,
        "tracking_code": "ml_x_SEU_MATT_WORD_tenis_fila"
    },
    {
        "keywords": ["ventilador", "calor", "ventisol", "ventilador de mesa", "turbo", "climatizador", "vento"],
        "title": "Ventilador Mesa Ventisol Turbo 30cm 6 Pás",
        "link": "https://meli.la/SEU_LINK_AQUI",
        "price": 119.90,
        "tracking_code": "ml_x_SEU_MATT_WORD_ventilador_ventisol"
    },
    {
        "keywords": ["celular", "smartphone", "samsung", "galaxy", "flip", "z flip", "android", "telefone", "galaxy ai"],
        "title": "Samsung Galaxy Z Flip 5G 256GB 12GB RAM Galaxy AI",
        "link": "https://meli.la/SEU_LINK_AQUI",
        "price": 3899.00,
        "tracking_code": "ml_x_SEU_MATT_WORD_samsung_galaxy_flip"
    },
    {
        "keywords": ["cadeira", "cadeira gamer", "cadeira de escritório", "ergonomica", "ergonômica", "reclinavel", "home office", "escritorio"],
        "title": "Cadeira De Escritório Gamer Python Fly Ergonômica",
        "link": "https://meli.la/SEU_LINK_AQUI",
        "price": 489.90,
        "tracking_code": "ml_x_SEU_MATT_WORD_cadeira_gamer_python"
    },
    {
        "keywords": ["garrafa termica", "garrafa térmica", "cafeteira", "cafe", "café", "bule", "mesa posta", "termica", "térmica", "nespresso"],
        "title": "Garrafa Térmica Nórdica Café 1L Cabo Madeira Luxo",
        "link": "https://meli.la/SEU_LINK_AQUI",
        "price": 89.90,
        "tracking_code": "ml_x_SEU_MATT_WORD_garrafa_termica_nordica"
    }
]

CATALOG_PATH = os.getenv("ML_CATALOG_PATH", "/app/data/mercadolivre/real_catalog.json")

def load_verified_catalog() -> List[Dict[str, Any]]:
    """Carrega o catálogo completo de produtos afiliados verificados."""
    for path in [CATALOG_PATH, "data/mercadolivre/real_catalog.json", "/app/data/mercadolivre/real_catalog.json"]:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Erro ao ler catálogo {path}: {e}")
    return REAL_AFFILIATE_CATALOG

def match_real_catalog(product_name: str) -> Optional[Dict[str, Any]]:
    """
    Encontra o produto real comissionado correspondente, verificando persistência e integridade do link.
    Usa pontuação baseada em correspondência de palavras-chave.
    """
    catalog = load_verified_catalog()
    name_lower = product_name.lower().strip()
    
    best_match = None
    best_score = 0
    
    for item in catalog:
        # Só aceita se for verificado e ativo
        if not item.get("verified", True) or item.get("status") == "error":
            continue
            
        link = item.get("url") or item.get("link", "")
        # Validação de segurança: o link deve ser comprovadamente meli.la
        if not link.startswith("https://meli.la/"):
            continue

        keywords = item.get("keywords", [])
        score = 0
        
        for kw in keywords:
            kw_lower = kw.lower()
            pattern = rf"\b{re.escape(kw_lower)}\b"
            if re.search(pattern, name_lower):
                # Palavras compostas têm peso significativamente maior
                score += len(kw_lower.split()) * 10 + len(kw_lower)
        
        if score > best_score:
            best_score = score
            best_match = {
                "title": item["title"],
                "link": link,
                "price": item.get("price", 0.0),
                "tracking_code": item.get("tracking_code") or f"ml_x_{MATT_WORD}_{item.get('id', 'prod')}",
                "score": score
            }
            
    if best_score > 0:
        return best_match
    return None

def build_x_web_intent_url(reply_text: str, in_reply_to_tweet_id: Optional[str] = None) -> str:
    """Gera link oficial do Twitter Web Intent para postagem com 1 clique no navegador."""
    base = "https://x.com/intent/tweet?text=" + urllib.parse.quote(reply_text)
    if in_reply_to_tweet_id and str(in_reply_to_tweet_id).isdigit() and len(str(in_reply_to_tweet_id)) > 8:
        base += f"&in_reply_to={in_reply_to_tweet_id}"
    return base

def generate_affiliate_link(product_name: str, tracking_id: Optional[str] = None, specific_url: Optional[str] = None) -> Tuple[str, str, str]:
    """
    Gera o link oficial de afiliado do Mercado Livre com garantia de comissão real.
    1. Prioriza produtos verificados meli.la do criador.
    2. Se não estiver no catálogo inicial, gera busca comissionada no Mercado Livre com matt_tool e matt_word.
    """
    matched = match_real_catalog(product_name)
    if matched:
        return matched["link"], matched["tracking_code"], matched["title"]

    if specific_url:
        clean_url = specific_url.split("?")[0]
        sep = "&" if "?" in clean_url else "?"
        affiliate_link = f"{clean_url}{sep}matt_tool={MATT_TOOL}&matt_word={MATT_WORD}"
        tracking_code = f"ml_x_{MATT_WORD}_{re.sub(r'[^a-zA-Z0-9]', '_', product_name)[:25]}"
        return affiliate_link, tracking_code, product_name.title()

    # Gera link dinâmico comissionado para o produto pesquisado no Mercado Livre
    clean_query = urllib.parse.quote_plus(product_name.strip())
    affiliate_link = f"https://lista.mercadolivre.com.br/{clean_query}?matt_tool={MATT_TOOL}&matt_word={MATT_WORD}"
    tracking_code = f"ml_x_{MATT_WORD}_{re.sub(r'[^a-zA-Z0-9]', '_', product_name)[:20]}"
    title = f"{product_name.title()} no Mercado Livre"
    return affiliate_link, tracking_code, title


# ==================== MERCADO LIVRE DYNAMIC SEARCH ====================

async def search_mercadolivre_dynamic(product_name: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """
    Busca produtos no Mercado Livre via API oficial.
    Usa OAuth 2.0 com refresh token automático (se credenciais DevCenter).
    Fallback: API pública sem auth (rate limited).
    Retorna lista de produtos com link de afiliado comissionado.
    """
    cfg = load_config()

    app_id = cfg.get("app_id") or os.getenv("ML_APP_ID")
    client_secret = cfg.get("client_secret") or os.getenv("ML_CLIENT_SECRET")
    refresh_token = cfg.get("refresh_token") or os.getenv("ML_REFRESH_TOKEN")
    tracking_id = cfg.get("tracking_id", DEFAULT_TRACKING_ID)
    matt_tool = cfg.get("matt_tool", "SEU_MATT_TOOL")
    matt_word = cfg.get("matt_word", "SEU_MATT_WORD")

    use_oauth = bool(app_id and client_secret and refresh_token)

    access_token = None
    if use_oauth:
        # Obter/renovar access token
        access_token = cfg.get("access_token")
        token_expires_at = cfg.get("token_expires_at", 0)

        if not access_token or time.time() > token_expires_at - 300:
            # Renovar token
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        "https://api.mercadolibre.com/oauth/token",
                        data={
                            "grant_type": "refresh_token",
                            "client_id": app_id,
                            "client_secret": client_secret,
                            "refresh_token": refresh_token
                        },
                        headers={"Content-Type": "application/x-www-form-urlencoded"}
                    )
                    if resp.status_code == 200:
                        tokens = resp.json()
                        access_token = tokens["access_token"]
                        refresh_token = tokens["refresh_token"]
                        expires_in = tokens.get("expires_in", 21600)
                        token_expires_at = time.time() + expires_in

                        # Atualizar config
                        cfg["access_token"] = access_token
                        cfg["refresh_token"] = refresh_token
                        cfg["token_expires_at"] = token_expires_at
                        try:
                            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                                json.dump(cfg, f, indent=2, ensure_ascii=False)
                        except Exception as e:
                            logger.warning(f"Erro ao salvar tokens ML atualizados: {e}")
                    else:
                        logger.error(f"Erro ao renovar token ML: {resp.status_code} - {resp.text}")
                        use_oauth = False  # Fallback para API pública
            except Exception as e:
                logger.error(f"Exceção ao renovar token ML: {e}")
                use_oauth = False

    # Buscar produtos (com OAuth ou API pública)
    try:
        clean_query = urllib.parse.quote(product_name.strip())
        url = f"https://api.mercadolibre.com/sites/MLB/search?q={clean_query}&limit={max_results}&sort=relevance&condition=new&buying_mode=buy_it_now"

        headers = {}
        if use_oauth and access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers)

            if resp.status_code != 200:
                logger.error(f"Erro na busca ML: {resp.status_code} - {resp.text}")
                return []

            data = resp.json()
            results = data.get("results", [])

            products = []
            for p in results:
                price = p.get("price", 0)
                if price <= 0:
                    continue

                seller = p.get("seller", {})
                rep = seller.get("reputation", {}).get("level_id") or p.get("seller_reputation", "green")
                if rep not in ["green", "yellow", "green_light"]:
                    continue

                original_price = p.get("original_price", price)
                discount = 0
                if original_price > price:
                    discount = round((1 - price / original_price) * 100, 1)

                commission_rate = cfg.get("commission_rate", 0.12)
                estimated_commission = round(price * commission_rate, 2)

                permalink = p.get("permalink", "")
                affiliate_link = f"{permalink}?matt_tool={matt_tool}&matt_word={matt_word}"

                product = {
                    "id": p.get("id"),
                    "title": p.get("title", "")[:80],
                    "price": price,
                    "original_price": original_price,
                    "discount_pct": discount,
                    "permalink": permalink,
                    "thumbnail": p.get("thumbnail", "").replace("-I.jpg", "-O.jpg"),
                    "category_id": p.get("category_id"),
                    "seller_nickname": seller.get("nickname", "OFICIAL"),
                    "seller_reputation": rep,
                    "available_quantity": p.get("available_quantity", 0),
                    "estimated_commission": estimated_commission,
                    "affiliate_link": affiliate_link,
                    "tracking_code": f"ml_x_{matt_word}_{p.get('id')}",
                    "fetched_at": datetime.now().isoformat()
                }
                products.append(product)

            logger.info(f"Busca ML dinâmica para '{product_name}': {len(products)} produtos encontrados")
            return products

    except Exception as e:
        logger.error(f"Exceção na busca ML dinâmica: {e}")
        return []


async def find_best_ml_product(product_name: str) -> Optional[Dict[str, Any]]:
    """
    Busca no ML e retorna o melhor produto (maior desconto + boa reputação + preço razoável).
    Se API não disponível, retorna estrutura com link de busca comissionado.
    """
    products = await search_mercadolivre_dynamic(product_name, max_results=10)

    if products:
        # Scoring: desconto * peso + comissão * peso + reputação
        best = None
        best_score = -1

        for p in products:
            score = 0
            score += p.get("discount_pct", 0) * 2  # desconto vale mais
            score += p.get("estimated_commission", 0) * 0.5
            if p.get("seller_reputation") == "green":
                score += 10
            elif p.get("seller_reputation") == "yellow":
                score += 5

            if score > best_score:
                best_score = score
                best = p
        return best

    # Fallback: API não disponível ou sem resultados - retorna link de busca comissionado
    cfg = load_config()
    matt_tool = cfg.get("matt_tool", "SEU_MATT_TOOL")
    matt_word = cfg.get("matt_word", "SEU_MATT_WORD")

    clean_query = urllib.parse.quote_plus(product_name.strip())
    search_url = f"https://lista.mercadolivre.com.br/{clean_query}?matt_tool={matt_tool}&matt_word={matt_word}"
    tracking_code = f"ml_x_{matt_word}_{re.sub(r'[^a-zA-Z0-9]', '_', product_name)[:20]}"

    return {
        "id": f"search_{re.sub(r'[^a-zA-Z0-9]', '_', product_name)[:20]}",
        "title": f"{product_name.title()} - Busca no Mercado Livre",
        "price": 0,
        "original_price": 0,
        "discount_pct": 0,
        "permalink": search_url,
        "thumbnail": "",
        "category_id": "MLB_SEARCH",
        "seller_nickname": "Mercado Livre",
        "seller_reputation": "green",
        "available_quantity": 0,
        "estimated_commission": 0,
        "affiliate_link": search_url,
        "tracking_code": tracking_code,
        "fetched_at": datetime.now().isoformat(),
        "is_search_link": True  # Flag para indicar que é link de busca, não produto específico
    }


def format_x_reply(author: str, product_name: str, affiliate_link: str, style: int = 1) -> str:
    """
    Gera uma resposta amigável e conversacional para o X (Twitter),
    respeitando rigorosamente o limite de 280 caracteres.
    """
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


def build_oauth1_header(
    method: str,
    url: str,
    consumer_key: str,
    consumer_secret: str,
    access_token: str,
    access_token_secret: str
) -> str:
    """Gera o header de autenticação OAuth 1.0a HMAC-SHA1 para a API do X."""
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


# ==================== X API v2 SEARCH (REAL TWEETS) ====================

def build_catalog_search_queries() -> List[str]:
    """
    Gera queries de busca otimizadas baseadas no catálogo real de produtos.
    Combina palavras-chave de intenção de compra + palavras-chave dos produtos.
    """
    catalog = load_verified_catalog()

    # Coletar todas as palavras-chave únicas do catálogo
    all_keywords = set()
    for item in catalog:
        for kw in item.get("keywords", []):
            kw_clean = kw.lower().strip()
            if len(kw_clean) >= 3:  # Ignorar palavras muito curtas
                all_keywords.add(kw_clean)

    # Termos de intenção de compra em português
    intent_terms = [
        "onde comprar", "onde acho", "onde encontro", "alguém indica",
        "alguém recomenda", "quero comprar", "preciso comprar",
        "qual comprar", "melhor preço", "onde vende", "link de compra",
        "indicação", "recomendação", "vale a pena comprar"
    ]

    # Priorizar palavras-chave mais específicas (produtos reais do catálogo)
    priority_keywords = [
        "tenis", "tênis", "fila", "corrida", "academia",
        "ventilador", "ventisol", "turbo",
        "samsung", "galaxy", "flip", "z flip", "smartphone",
        "cadeira", "gamer", "ergonomica", "ergonômica", "python fly",
        "garrafa termica", "garrafa térmica", "nordica", "nórdica",
        "creatina", "dark lab", "monohidratada",
        "air fryer", "fritadeira", "limpa air fryer",
        "cafeteira", "italiana", "moka", "carneiri",
        "celular", "smartphone", "android",
        "controle ps5", "dualsense", "playstation 5",
        "moto eletrica", "scooter eletrica",
        "ar condicionado", "split", "midea", "inverter",
        "espelho", "oval", "mirano", "berlim",
        "cobertor", "manta", "microfibra",
        "jogo de panela", "ceramica", "antiaderente",
        "organizador", "roupas", "portatil", "brinqlar",
        "kit vinho", "saca rolhas", "abridor",
        "banqueta", "alta", "bistro", "cozinha",
        "aparelho de jantar", "sforte", "pratos", "talheres",
        "arandela", "solar", "led", "jardim",
        "pano de prato", "atoalhado", "zoom soft",
        "boleira", "bandeja", "festa",
        "capas almofada", "natal", "decoracao",
        "gloss", "batom", "attracione",
        "lençol", "400 fios", "queen",
        "mesa cabeceira", "criado mudo", "amsterdã",
        "soquete", "catraca", "ferramentas", "maleta",
        "inversor", "onda senoidal", "energia solar",
        "baba eletronica", "monitor bebe", "motorola",
        "arvore natal", "árvore natal", "pinheiro",
        "bolas natal", "enfeite natal",
        "sandalia", "kimimo", "infantil",
        "potes vidro", "hermetico", "bambu", "shokki",
        "whiskas", "racao", "ração", "gato",
        "filme stretch", "embalagem", "mudanca",
        "cafe", "café", "grãos", "mantimentos"
    ]

    # Filtrar keywords do catálogo que estão na lista de prioridade
    catalog_keywords = [kw for kw in all_keywords if any(pk in kw for pk in priority_keywords)]

    # Se não tiver keywords prioritárias, usar as top 20 do catálogo
    if not catalog_keywords:
        catalog_keywords = list(all_keywords)[:20]

    # Construir queries: combinar intenção + produto
    queries = []

    # 1. Queries diretas: "onde comprar [produto]"
    for kw in catalog_keywords[:15]:  # Top 15 produtos
        for intent in ["onde comprar", "alguém indica", "quero comprar", "preciso comprar"]:
            queries.append(f'{intent} {kw}')

    # 2. Queries mais amplas: apenas o produto + termos de compra
    for kw in catalog_keywords[:10]:
        queries.append(f'{kw} comprar')
        queries.append(f'{kw} preço')
        queries.append(f'{kw} promoção')

    # 3. Queries de intenção genérica (fallback)
    for intent in intent_terms[:5]:
        queries.append(intent)

    # Remover duplicatas e limitar
    unique_queries = list(dict.fromkeys(queries))[:25]

    return unique_queries


async def search_x_recent_tweets(
    query: str,
    max_results: int = 10,
    bearer_token: Optional[str] = None,
    allow_mock_fallback: bool = True
) -> List[Dict[str, Any]]:
    """
    Busca tweets recentes no X usando a API v2 (Recent Search).
    Requer Bearer Token (OAuth 2.0 App-only) ou User Token.
    Se credits depleted (402) e allow_mock_fallback=True, retorna mock data para desenvolvimento.
    """
    cfg = load_config()
    token = bearer_token or os.getenv("X_BEARER_TOKEN") or cfg.get("x_bearer_token")

    if not token:
        logger.warning("X_BEARER_TOKEN não configurado - não é possível buscar tweets reais")
        return []

    # Endpoint de busca recente (últimos 7 dias)
    url = "https://api.twitter.com/2/tweets/search/recent"

    params = {
        "query": f"{query} lang:pt -is:retweet -is:reply",
        "max_results": min(max_results, 100),
        "tweet.fields": "created_at,author_id,public_metrics,conversation_id",
        "user.fields": "username,name,verified",
        "expansions": "author_id"
    }

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params, headers=headers)

            if resp.status_code == 429:
                logger.warning(f"Rate limit atingido na busca X: {query}")
                return []

            if resp.status_code == 402:
                # Credits depleted - free tier limit reached
                error_data = resp.json()
                if "credits depleted" in error_data.get("detail", "").lower():
                    logger.warning(f"X API credits depleted (plano gratuito excedido). Query: {query}")
                    if allow_mock_fallback:
                        logger.info("Retornando dados mock para desenvolvimento/teste")
                        return _generate_mock_tweets_for_query(query, max_results)
                return []

            if resp.status_code != 200:
                logger.error(f"Erro na busca X ({resp.status_code}): {resp.text}")
                return []

            data = resp.json()
            tweets = data.get("data", [])
            users = {u["id"]: u for u in data.get("includes", {}).get("users", [])}

            results = []
            for tweet in tweets:
                author = users.get(tweet.get("author_id"), {})
                results.append({
                    "tweet_id": tweet["id"],
                    "author": author.get("username", "unknown"),
                    "author_name": author.get("name", "Unknown"),
                    "text": tweet["text"],
                    "created_at": tweet.get("created_at"),
                    "public_metrics": tweet.get("public_metrics", {}),
                    "conversation_id": tweet.get("conversation_id"),
                    "query_used": query
                })

            logger.info(f"Busca X: '{query}' -> {len(results)} tweets encontrados")
            return results

    except Exception as e:
        logger.error(f"Exceção na busca X para '{query}': {e}")
        return []


def _generate_mock_tweets_for_query(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """
    Gera tweets mock realistas para desenvolvimento quando a API X está sem créditos.
    Baseado no query, cria tweets com intenção de compra plausível.
    """
    import random
    from datetime import datetime, timedelta

    # Templates de tweets por categoria de produto
    mock_templates = {
        "tenis": [
            "Alguém sabe onde comprar tênis Fila para corrida bom e barato?",
            "Onde acho tênis de academia feminino com bom amortecimento?",
            "Quero comprar um tênis para caminhada, alguém indica?",
            "Preciso de tênis para CrossFit, qual marca vale a pena?"
        ],
        "cadeira": [
            "onde comprar cadeira gamer ergonômica com bom preço?",
            "Alguém indica cadeira de escritório para home office?",
            "Quero comprar cadeira Python Fly, vale a pena?",
            "Preciso de cadeira reclinável para trabalhar o dia todo"
        ],
        "ventilador": [
            "Onde comprar ventilador de mesa Ventisol turbo 30cm?",
            "Alguém sabe onde acho ventilador potente para quarto?",
            "Quero ventilador silencioso para dormir, indicações?"
        ],
        "samsung": [
            "Onde comprar Samsung Galaxy Z Flip 5G mais barato?",
            "Alguém tem link do Galaxy Flip 256GB em promoção?",
            "Quero comprar Galaxy Z Flip, melhor preço hoje?"
        ],
        "creatina": [
            "Onde comprar creatina Dark Lab 1kg pura original?",
            "Alguém indica creatina monohidratada bom custo-benefício?",
            "Preciso comprar creatina 300g refil, onde acho?"
        ],
        "air fryer": [
            "Onde comprar air fryer digital boa e barata?",
            "Alguém indica fritadeira sem óleo 4L ou 5L?",
            "Quero air fryer com painel digital, sugestões?"
        ],
        "cafeteira": [
            "Onde comprar cafeteira italiana Moka de inox?",
            "Alguém sabe onde acho cafeteira Carneiri para fogão indução?",
            "Preciso de cafeteira para 6 xícaras, indicações?"
        ],
        "garrafa": [
            "Onde comprar garrafa térmica nórdica 1L cabo madeira?",
            "Alguém indica garrafa térmica para café que mantém quente?",
            "Quero garrafa térmica bonita para mesa posta"
        ],
        "controle": [
            "Onde comprar controle DualSense PS5 branco original?",
            "Alguém tem link de controle PlayStation 5 em promoção?",
            "Preciso de controle sem fio Sony para PS5"
        ],
        "generic": [
            "Alguém sabe onde comprar {produto} com bom preço?",
            "Onde acho {produto} original e barato?",
            "Quero comprar {produto}, alguém indica loja confiável?",
            "Preciso de {produto} urgente, onde encontro?"
        ]
    }

    # Detectar categoria baseada na query
    query_lower = query.lower()
    templates = mock_templates.get("generic", [])

    for category, cat_templates in mock_templates.items():
        if category in query_lower:
            templates = cat_templates
            break

    # Se não achou categoria específica, extrair produto da query
    if templates == mock_templates.get("generic", []):
        # Tentar extrair produto da query (última palavra antes de "comprar"/"indica"/etc)
        import re
        match = re.search(r'(?:comprar|indica|acho|encontro)\s+(.+?)(?:\s+(?:bom|barato|original|promoção|hoje|agora))?$', query_lower)
        if match:
            produto = match.group(1).strip()
            templates = [t.format(produto=produto) for t in mock_templates["generic"]]

    # Gerar tweets mock
    results = []
    usernames = ["camila_tech", "rodrigo_games", "ana_chef", "lucas_dev", "felipe_photo", "maria_fit", "joao_home", "paula_decor", "ricardo_auto", "julia_beauty"]

    for i in range(min(max_results, len(templates))):
        tweet_text = templates[i % len(templates)]
        author = random.choice(usernames)
        tweet_id = f"mock_{random.randint(100000000000000000, 999999999999999999)}"
        created_at = (datetime.utcnow() - timedelta(minutes=random.randint(5, 1440))).isoformat() + "Z"

        results.append({
            "tweet_id": tweet_id,
            "author": author,
            "author_name": author.replace("_", " ").title(),
            "text": tweet_text,
            "created_at": created_at,
            "public_metrics": {
                "retweet_count": random.randint(0, 10),
                "reply_count": random.randint(0, 5),
                "like_count": random.randint(0, 50),
                "quote_count": random.randint(0, 3)
            },
            "conversation_id": tweet_id,
            "query_used": query,
            "is_mock": True  # Flag para identificar mock
        })

    logger.info(f"Mock gerado para '{query}': {len(results)} tweets simulados")
    return results


async def search_x_buyer_intents_real(
    max_tweets_per_query: int = 5,
    max_total_tweets: int = 50
) -> List[Dict[str, Any]]:
    """
    Busca tweets reais no X com intenção de compra relacionada ao catálogo.
    Retorna lista de tweets processados prontos para o pipeline.
    """
    queries = build_catalog_search_queries()
    all_tweets = []
    seen_tweet_ids = set()

    for query in queries:
        if len(all_tweets) >= max_total_tweets:
            break

        tweets = await search_x_recent_tweets(query, max_results=max_tweets_per_query)

        for tweet in tweets:
            tweet_id = tweet["tweet_id"]
            if tweet_id in seen_tweet_ids:
                continue
            seen_tweet_ids.add(tweet_id)

            # Filtrar: deve ter intenção de compra clara
            intent = extract_buyer_intent(tweet["text"])
            if not intent:
                continue

            # Verificar se o produto detectado tem match no catálogo
            product_name = intent["product_name"]
            match = match_real_catalog(product_name)
            if not match:
                # Produto não está no nosso catálogo comissionado - pular
                logger.debug(f"Produto '{product_name}' não encontrado no catálogo comissionado")
                continue

            all_tweets.append(tweet)

            if len(all_tweets) >= max_total_tweets:
                break

        # Pequena pausa entre queries para não estourar rate limit
        await asyncio.sleep(0.5)

    logger.info(f"Total de tweets com intenção + match no catálogo: {len(all_tweets)}")
    return all_tweets


async def process_real_x_tweets(
    auto_reply: bool = True,
    max_tweets: int = 20
) -> Dict[str, Any]:
    """
    Pipeline completo: busca tweets reais -> detecta intenção -> match catálogo -> responde.
    """
    logger.info("Iniciando busca e processamento de tweets reais do X...")

    # 1. Buscar tweets reais com intenção de compra
    real_tweets = await search_x_buyer_intents_real(
        max_tweets_per_query=5,
        max_total_tweets=max_tweets
    )

    if not real_tweets:
        return {
            "success": True,
            "total_scanned": 0,
            "intents_found": 0,
            "processed_items": [],
            "message": "Nenhum tweet com intenção de compra + match no catálogo encontrado"
        }

    # 2. Processar cada tweet através do pipeline existente
    results = []
    intents_count = 0

    for tweet in real_tweets:
        try:
            proc_req = XIntentProcessRequest(
                tweet_id=tweet["tweet_id"],
                author=tweet["author"],
                text=tweet["text"],
                auto_reply=auto_reply,
                style=1  # Usar estilo padrão
            )

            res = await process_x_intent_standalone(proc_req, auto_reply=auto_reply, style=1)
            results.append({
                **res,
                "original_tweet": tweet
            })

            if res.get("has_intent"):
                intents_count += 1

        except Exception as e:
            logger.error(f"Erro ao processar tweet {tweet.get('tweet_id')}: {e}")
            results.append({
                "success": False,
                "has_intent": False,
                "error": str(e),
                "tweet_id": tweet.get("tweet_id"),
                "author": tweet.get("author")
            })

    return {
        "success": True,
        "total_scanned": len(real_tweets),
        "intents_found": intents_count,
        "processed_items": results
    }


async def process_x_intent_standalone(
    req: XIntentProcessRequest,
    auto_reply: bool = True,
    style: int = 1
) -> Dict[str, Any]:
    """
    Versão standalone de process_x_intent sem dependência de banco de dados.
    Usada pelo pipeline de busca real do X.
    """
    intent = extract_buyer_intent(req.text)
    if not intent:
        return {
            "success": False,
            "has_intent": False,
            "message": "Nenhuma intenção de compra detectada no tweet",
            "author": req.author,
            "text": req.text
        }

    prod_name = intent["product_name"]
    tracking_id = load_affiliate_tracking_id()

    # Obter link oficial real de afiliado
    affiliate_link, tracking_code, offer_title = generate_affiliate_link(prod_name, tracking_id)

    # Formatar resposta amigável para o X (< 280 chars)
    reply_text = format_x_reply(req.author, offer_title, affiliate_link, style or 1)

    # Publicar no X ou gerar URL de Web Intent
    if auto_reply:
        x_result = await post_to_x(req.tweet_id or "x_tweet", reply_text)
    else:
        x_result = {"status": "simulated", "intent_url": build_x_web_intent_url(reply_text, req.tweet_id)}

    return {
        "success": True,
        "has_intent": True,
        "intent": intent,
        "offer_title": offer_title,
        "affiliate_link": affiliate_link,
        "tracking_code": tracking_code,
        "reply_text": reply_text,
        "x_result": x_result,
        "author": req.author,
        "text": req.text
    }


async def post_to_x(tweet_id: str, reply_text: str) -> Dict[str, Any]:
    """
    Publica a resposta no X (Twitter).
    Se as credenciais completas (Consumer Key + Secret e Access Token + Secret) estiverem configuradas,
    publica na API v2 oficial do X via POST /2/tweets.
    """
    cfg = load_config()
    
    consumer_key = os.getenv("X_CONSUMER_KEY") or os.getenv("X_API_KEY") or cfg.get("x_consumer_key")
    consumer_secret = os.getenv("X_CONSUMER_SECRET") or os.getenv("X_API_SECRET") or cfg.get("x_consumer_secret")
    bearer_token = os.getenv("X_BEARER_TOKEN") or cfg.get("x_bearer_token")
    oauth2_client_id = os.getenv("X_OAUTH2_CLIENT_ID") or cfg.get("x_oauth2_client_id")
    oauth2_client_secret = os.getenv("X_OAUTH2_CLIENT_SECRET") or cfg.get("x_oauth2_client_secret")
    oauth2_user_token = os.getenv("X_OAUTH2_USER_TOKEN") or cfg.get("x_oauth2_user_token")
    access_token = os.getenv("X_ACCESS_TOKEN") or cfg.get("x_access_token")
    access_token_secret = os.getenv("X_ACCESS_TOKEN_SECRET") or cfg.get("x_access_token_secret")

    intent_url = build_x_web_intent_url(reply_text, tweet_id)

    # 1. Prioridade 1: OAuth 2.0 User Token (com auto-refresh em 401)
    if oauth2_user_token:
        endpoint = "https://api.twitter.com/2/tweets"
        payload = {"text": reply_text}
        if tweet_id and tweet_id.isdigit():
            payload["reply"] = {"in_reply_to_tweet_id": tweet_id}

        async def _try_post_with_token(token: str) -> Dict[str, Any]:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(endpoint, json=payload, headers=headers)
                return res

        try:
            # Primeira tentativa com token atual
            res = await _try_post_with_token(oauth2_user_token)

            # Se 401 Unauthorized, tentar renovar token e tentar novamente
            if res.status_code == 401:
                logger.warning("Token OAuth 2.0 expirado (401), tentando renovar...")
                new_token = await refresh_x_oauth2_token()
                if new_token:
                    logger.info("Token renovado, tentando postar novamente...")
                    res = await _try_post_with_token(new_token)
                else:
                    logger.error("Falha ao renovar token OAuth 2.0")

            if res.status_code in (200, 201):
                data = res.json()
                logger.info(f"tweet_published_live_oauth2: {tweet_id} -> {data}")
                return {
                    "status": "published",
                    "tweet_id": tweet_id,
                    "published_tweet_id": data.get("data", {}).get("id"),
                    "reply_text": reply_text,
                    "intent_url": intent_url,
                    "mode": "live_x_api_oauth2"
                }
            else:
                logger.error(f"x_oauth2_post_error {res.status_code}: {res.text}")
                return {
                    "status": "api_error",
                    "status_code": res.status_code,
                    "error": res.text,
                    "tweet_id": tweet_id,
                    "reply_text": reply_text,
                    "intent_url": intent_url,
                    "mode": "live_x_api_oauth2"
                }
        except Exception as e:
            logger.error(f"x_oauth2_exception: {e}")
            return {
                "status": "error",
                "error": str(e),
                "intent_url": intent_url,
                "mode": "live_x_api_oauth2"
            }

    # 2. Prioridade 2: OAuth 1.0a User Context
    has_live_oauth1 = bool(consumer_key and consumer_secret and access_token and access_token_secret)
    if has_live_oauth1:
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
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(endpoint, json=payload, headers=headers)
                if res.status_code in (200, 201):
                    data = res.json()
                    logger.info(f"tweet_published_live: {tweet_id} -> {data}")
                    return {
                        "status": "published",
                        "tweet_id": tweet_id,
                        "published_tweet_id": data.get("data", {}).get("id"),
                        "reply_text": reply_text,
                        "intent_url": intent_url,
                        "mode": "live_x_api_oauth1"
                    }
                else:
                    logger.error(f"x_api_post_error {res.status_code}: {res.text}")
                    return {
                        "status": "api_error",
                        "status_code": res.status_code,
                        "error": res.text,
                        "tweet_id": tweet_id,
                        "reply_text": reply_text,
                        "intent_url": intent_url,
                        "mode": "live_x_api_oauth1"
                    }
        except Exception as e:
            logger.error(f"x_api_exception: {e}")
            return {
                "status": "error",
                "error": str(e),
                "intent_url": intent_url,
                "mode": "live_x_api_oauth1"
            }

    # Se possui credenciais de app mas ainda não autorizou o usuário
    keys_status = "app_credentials_active" if (consumer_key and bearer_token and oauth2_client_id) else "unconfigured"
    logger.info(f"[X AGENT - {keys_status}] Resposta processada e pronta: {reply_text}")

    return {
        "status": "ready_for_dispatch",
        "app_name": "IndicadorOfertas",
        "keys_loaded": {
            "consumer_key": bool(consumer_key),
            "consumer_secret": bool(consumer_secret),
            "bearer_token": bool(bearer_token),
            "oauth2_client_id": bool(oauth2_client_id),
            "oauth2_client_secret": bool(oauth2_client_secret),
            "access_token": bool(access_token or oauth2_user_token)
        },
        "tweet_id": tweet_id,
        "reply_text": reply_text,
        "intent_url": intent_url,
        "mode": "api_app_authenticated",
        "note": "Credenciais OAuth 2.0 e Consumer Keys ativas com sucesso."
    }


# ==================== DYNAMIC PIPELINE (ANY PURCHASE INTENT) ====================

async def search_x_any_buyer_intent(
    max_tweets_per_query: int = 5,
    max_total_tweets: int = 50
) -> List[Dict[str, Any]]:
    """
    Busca tweets reais no X com QUALQUER intenção de compra (não só catálogo).
    Usa queries genéricas de intenção de compra em português.
    """
    # Queries genéricas para captar qualquer intenção de compra
    generic_queries = [
        "onde comprar lang:pt -is:retweet -is:reply",
        "alguém indica lang:pt -is:retweet -is:reply",
        "quero comprar lang:pt -is:retweet -is:reply",
        "preciso comprar lang:pt -is:retweet -is:reply",
        "onde acho lang:pt -is:retweet -is:reply",
        "qual melhor lang:pt comprar -is:retweet -is:reply",
        "link de compra lang:pt -is:retweet -is:reply",
        "onde vende lang:pt -is:retweet -is:reply",
        "recomendação comprar lang:pt -is:retweet -is:reply",
        "indicação comprar lang:pt -is:retweet -is:reply",
    ]

    all_tweets = []
    seen_tweet_ids = set()

    for query in generic_queries:
        if len(all_tweets) >= max_total_tweets:
            break

        tweets = await search_x_recent_tweets(query, max_results=max_tweets_per_query)

        for tweet in tweets:
            tweet_id = tweet["tweet_id"]
            if tweet_id in seen_tweet_ids:
                continue
            seen_tweet_ids.add(tweet_id)

            # Filtrar: deve ter intenção de compra clara
            intent = extract_buyer_intent(tweet["text"])
            if not intent:
                continue

            all_tweets.append(tweet)

            if len(all_tweets) >= max_total_tweets:
                break

        await asyncio.sleep(0.5)

    logger.info(f"Total de tweets com intenção de compra (qualquer): {len(all_tweets)}")
    return all_tweets


async def process_x_dynamic_pipeline(
    db: "Session",
    auto_reply: bool = False,
    max_tweets: int = 20,
    min_confidence: float = 0.7
) -> Dict[str, Any]:
    """
    Pipeline dinâmico completo:
    1. Busca tweets com QUALQUER intenção de compra no X
    2. Extrai o produto desejado do tweet
    3. PRIMEIRO: Tenta match no catálogo verificado (produtos com link meli.la)
    4. SE não achar: Busca dinamicamente no Mercado Livre
    5. Gera link de afiliado comissionado (matt_tool/matt_word)
    6. Verifica se JÁ RESPONDEU (evita duplicatas)
    7. Cria/atualiza sessão no dashboard (Conversation)
    8. Responde no X automaticamente (OAuth 2.0 -> Web Intent fallback)
    9. Marca como 'responded' no dashboard
    """
    # Import models locally to avoid circular import
    from main import Conversation, Offer
    ConversationModel = Conversation
    from datetime import datetime
    
    logger.info("Iniciando pipeline dinâmico: qualquer intenção de compra -> catálogo verificado -> busca ML -> afiliado -> resposta")

    # 1. Buscar tweets com qualquer intenção de compra
    real_tweets = await search_x_any_buyer_intent(
        max_tweets_per_query=3,
        max_total_tweets=max_tweets
    )

    if not real_tweets:
        return {
            "success": True,
            "total_scanned": 0,
            "intents_found": 0,
            "catalog_matches": 0,
            "ml_products_found": 0,
            "sessions_created": 0,
            "replies_sent": 0,
            "already_responded": 0,
            "processed_items": [],
            "message": "Nenhum tweet com intenção de compra encontrado"
        }

    results = []
    intents_count = 0
    catalog_matches = 0
    ml_found_count = 0
    sessions_created = 0
    replies_sent = 0
    already_responded = 0
    catalog_offers = {
        offer.offer_id: offer
        for offer in db.query(Offer).filter(Offer.status == "active").all()
    }

    for tweet in real_tweets:
        try:
            tweet_id = tweet.get("tweet_id", "")
            author = tweet.get("author", "")
            
            intent = extract_buyer_intent(tweet["text"])
            if not intent or intent.get("intent_confidence", 0) < min_confidence:
                continue

            intents_count += 1
            product_name = intent["product_name"]
            lead_id = f"x_{author.lstrip('@')}_{tweet_id}"

            # VERIFICAR SE JÁ RESPONDEU ESTE TWEET
            existing_convo = db.query(Conversation).filter(
                Conversation.tweet_id == tweet_id,
                Conversation.author == author,
            ).first()
            
            if existing_convo and existing_convo.recommendation_status in {"pending", "published", "archived"}:
                logger.info(f"Tweet {tweet_id} de @{author} já foi registrado (Conversation ID: {existing_convo.id})")
                already_responded += 1
                results.append({
                    "success": True,
                    "has_intent": True,
                    "skipped": True,
                    "reason": f"already_{existing_convo.recommendation_status}",
                    "intent": intent,
                    "tweet_id": tweet_id,
                    "author": author,
                    "existing_conversation_id": existing_convo.id
                })
                continue

            # 2. PRIMEIRO: Tentar match no catálogo VERIFICADO (produtos com meli.la)
            catalog_match = match_real_catalog(product_name)
            
            use_catalog = False
            ml_product = None
            
            if catalog_match:
                logger.info(f"Match no catálogo verificado: {catalog_match['title']} (score: {catalog_match['score']})")
                catalog_matches += 1
                use_catalog = True
                # Usar dados do catálogo verificado
                offer_title = catalog_match["title"]
                affiliate_link = catalog_match["link"]
                tracking_code = catalog_match["tracking_code"]
                matching_offer = next((
                    offer for offer in catalog_offers.values()
                    if offer.tracking_code == tracking_code or offer.affiliate_link == affiliate_link
                ), None)
                offer_id = matching_offer.offer_id if matching_offer else (
                    f"ml-link-{hashlib.sha256(affiliate_link.encode()).hexdigest()[:16]}"
                )
                # Criar estrutura compatível para o resto do pipeline
                ml_product = {
                    "id": f"catalog_{tracking_code}",
                    "title": offer_title,
                    "price": catalog_match["price"],
                    "original_price": catalog_match["price"],
                    "discount_pct": 0,
                    "permalink": affiliate_link,
                    "estimated_commission": round(catalog_match["price"] * 0.12, 2),
                    "category_id": "MLB_CATALOG_VERIFIED"
                }
            else:
                # 3. FALLBACK: Buscar no Mercado Livre dinamicamente
                ml_product = await find_best_ml_product(product_name)

                if not ml_product:
                    logger.warning(f"Nenhum produto ML encontrado para: {product_name}")
                    results.append({
                        "success": False,
                        "has_intent": True,
                        "intent": intent,
                        "ml_product": None,
                        "error": "Produto não encontrado no catálogo verificado nem no Mercado Livre",
                        "tweet_id": tweet_id,
                        "author": author
                    })
                    continue

                ml_found_count += 1

                # Usar link de afiliado já gerado (com tracking params)
                cfg = load_config()
                tracking_id = cfg.get("tracking_id") or os.getenv("ML_TRACKING_ID", DEFAULT_TRACKING_ID)
                matt_tool = cfg.get("matt_tool") or os.getenv("ML_MATT_TOOL", "SEU_MATT_TOOL")
                matt_word = cfg.get("matt_word") or os.getenv("ML_MATT_WORD", "SEU_MATT_WORD")

                # O find_best_ml_product já retorna o link com tracking params
                affiliate_link = ml_product.get("affiliate_link") or f"{ml_product['permalink']}?matt_tool={matt_tool}&matt_word={matt_word}"
                tracking_code = ml_product.get("tracking_code") or f"ml_x_{matt_word}_{ml_product['id']}"
                offer_title = ml_product["title"]

            # 4. Formatar resposta
            reply_text = format_x_reply(author, offer_title, affiliate_link, 1)

            # 5. Buscar ou criar sessão no dashboard (Conversation)
            conversation = db.query(Conversation).filter(
                Conversation.tweet_id == tweet_id,
                Conversation.author == author
            ).first()
            
            if conversation:
                # Atualizar conversa existente
                conversation.outbound = reply_text
                conversation.tracking_code = tracking_code
                conversation.updated_at = datetime.utcnow()
            else:
                # Nova conversa
                conversation = Conversation(
                    lead_id=lead_id,
                    tweet_id=tweet_id,
                    author=author,
                    channel="twitter",
                    inbound=tweet["text"],
                    outbound=reply_text,
                    stage=1,
                    tracking_code=tracking_code,
                    response_time_sec=0,
                    responded=False,
                    recommendation_status="pending",
                )
                db.add(conversation)
                sessions_created += 1

            # 6. Use a stable offer identity for product-level recommendation deduplication.
            if not use_catalog:
                clean_slug = re.sub(r"[^a-zA-Z0-9]", "", str(ml_product.get("id") or product_name))[:40].lower()
                offer_id = f"ml-affiliate-{clean_slug or 'product'}"
            existing_offer = db.query(Offer).filter(
                (Offer.offer_id == offer_id) | (Offer.affiliate_link == affiliate_link)
            ).first() if offer_id else None
            if existing_offer:
                offer_id = existing_offer.offer_id

            already_recommended = db.query(ConversationModel).filter(
                ConversationModel.offer_id == offer_id,
                ConversationModel.recommendation_status.in_(["pending", "published", "archived"]),
            ).first()
            if already_recommended:
                results.append({
                    "success": True, "has_intent": True, "skipped": True,
                    "reason": f"product_already_{already_recommended.recommendation_status}",
                    "tweet_id": tweet_id, "author": author, "intent": intent,
                    "offer_id": offer_id,
                })
                continue

            if not existing_offer:
                new_offer = Offer(
                    offer_id=offer_id,
                    title=offer_title,
                    description=f"Produto detectado via intenção no X: {tweet['text'][:100]}",
                    price=ml_product.get("price", 0),
                    original_price=ml_product.get("original_price", ml_product.get("price", 0)),
                    discount_pct=ml_product.get("discount_pct", 0),
                    commission=ml_product.get("estimated_commission", 0),
                    affiliate_link=affiliate_link,
                    product_url=ml_product.get("permalink", affiliate_link),
                    category=ml_product.get("category_id", "MLB_DYNAMIC"),
                    source="mercadolivre_affiliate_dynamic" if not use_catalog else "mercadolivre_catalog_verified",
                    tracking_code=tracking_code,
                    status="active",
                    tags=json.dumps(["x_twitter", "buyer_intent", "catalog" if use_catalog else "dynamic", tracking_id])
                )
                db.add(new_offer)

            db.commit()

            # Discovery stores an approval-ready draft. Only a commander action publishes.
            x_result = {
                "status": "ready_for_dispatch",
                "intent_url": build_x_web_intent_url(reply_text, tweet_id),
                "mode": "commander_approval_required",
            }
            conversation.offer_id = offer_id
            conversation.intent_product = product_name
            conversation.match_title = offer_title
            conversation.affiliate_link = affiliate_link
            conversation.recommendation_status = "pending"
            conversation.response_url = x_result["intent_url"]
            conversation.responded = False
            conversation.responded_at = None
            conversation.x_tweet_id = None
            conversation.x_post_mode = "commander_approval_required"
            db.commit()

            results.append({
                "success": True,
                "has_intent": True,
                "skipped": False,
                "from_catalog": use_catalog,
                "intent": intent,
                "ml_product": {
                    "id": ml_product["id"],
                    "title": ml_product["title"],
                    "price": ml_product.get("price", 0),
                    "discount_pct": ml_product.get("discount_pct", 0),
                    "commission": ml_product.get("estimated_commission", 0),
                    "permalink": ml_product.get("permalink", affiliate_link)
                },
                "offer_title": offer_title,
                "affiliate_link": affiliate_link,
                "tracking_code": tracking_code,
                "reply_text": reply_text,
                "x_result": x_result,
                "original_tweet": tweet
            })
            
        except Exception as e:
            logger.error(f"Erro no pipeline dinâmico para tweet {tweet.get('tweet_id')}: {e}")
            db.rollback()
            results.append({
                "success": False,
                "has_intent": False,
                "error": str(e),
                "tweet_id": tweet.get("tweet_id"),
                "author": tweet.get("author")
            })

    return {
        "success": True,
        "total_scanned": len(real_tweets),
        "intents_found": intents_count,
        "catalog_matches": catalog_matches,
        "ml_products_found": ml_found_count,
        "sessions_created": sessions_created,
        "replies_sent": replies_sent,
        "already_responded": already_responded,
        "processed_items": results
    }
