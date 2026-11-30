"""Render and publish the public Mercado Livre affiliate catalog."""

from __future__ import annotations

import asyncio
import base64
import html
import logging
import os
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qsl, parse_qs, urlencode, urlsplit, urlunsplit

logger = logging.getLogger(__name__)

GITHUB_REPOSITORY = "asizaguirre/achoulevou-legal"
PUBLIC_CATALOG_URL = "https://asizaguirre.github.io/achoulevou-legal/"
_sync_task: asyncio.Task[None] | None = None
_sync_generation = 0


def _price_value(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if not value:
        return None
    normalized = str(value).strip().replace("R$", "").replace(" ", "")
    if "," in normalized:
        normalized = normalized.replace(".", "").replace(",", ".")
    try:
        return float(normalized)
    except ValueError:
        return None


def _price_label(value: Any) -> str:
    if not value:
        return "Ver preço no ML"
    if isinstance(value, str) and value.strip().startswith("R$"):
        return value.strip()
    price = _price_value(value)
    if price is None:
        return "Ver preço no ML"
    return f"R$ {price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _resolve_public_product_url(product: dict[str, Any]) -> str | None:
    image_url = str(product.get("image_url") or "").strip()
    image_id_match = re.search(r"(ML[ABU])-?(\d{8,})(?!\d)", image_url, re.IGNORECASE)
    if not image_id_match:
        return None
    image_id = f"{image_id_match.group(1).upper()}{image_id_match.group(2)}"
    if not image_id.startswith("MLB"):
        return None

    original_url = str(product.get("url") or "").strip()
    if not original_url:
        return None
    parsed_url = urlsplit(original_url)
    query = parse_qs(parsed_url.query)
    target_url = query.get("url", [original_url])[0]
    target_path = urlsplit(target_url).path
    target_id_match = re.search(r"(ML[ABU])-?(\d{8,})(?!\d)", target_path, re.IGNORECASE)
    target_id = (
        f"{target_id_match.group(1).upper()}{target_id_match.group(2)}"
        if target_id_match
        else None
    )
    if target_id and target_id != image_id:
        return None

    hostname = (parsed_url.hostname or "").lower()
    is_marketplace_host = hostname == "mercadolivre.com.br" or hostname.endswith(
        ".mercadolivre.com.br"
    )
    if target_id and is_marketplace_host and (
        "/social/affiliate/redirect" in parsed_url.path or "/social/" not in parsed_url.path
    ):
        return original_url

    tracking_params = [
        (key, value)
        for key, value in parse_qsl(parsed_url.query)
        if key in {"matt_tool", "matt_word"}
    ]
    return urlunsplit(
        (
            "https",
            "www.mercadolivre.com.br",
            f"/p/{image_id}",
            urlencode(tracking_params),
            "",
        )
    )


def _load_public_products() -> list[dict[str, Any]]:
    from main import Offer, SessionLocal
    from social_publisher import ensure_affiliate_url, load_full_catalog

    products = load_full_catalog()
    db = SessionLocal()
    try:
        offers = db.query(Offer).all()
        inactive_ids = {str(offer.offer_id) for offer in offers if offer.status != "active"}
        product_indexes = {str(product.get("id")): index for index, product in enumerate(products)}

        for offer in offers:
            if offer.status != "active":
                continue
            title = offer.title or "Oferta Mercado Livre"
            product_url = ensure_affiliate_url(offer.affiliate_link or offer.product_url or "")
            if not product_url:
                continue

            created_at = offer.created_at.isoformat() if offer.created_at else ""
            product = {
                "id": str(offer.offer_id),
                "title": title,
                "url": product_url,
                "image_url": offer.image_url or "",
                "price": offer.price if offer.price is not None else "",
                "created_at": created_at,
            }
            existing_index = product_indexes.get(product["id"])
            if existing_index is None:
                product_indexes[product["id"]] = len(products)
                products.append(product)
            else:
                products[existing_index].update(product)
    finally:
        db.close()

    return [product for product in products if str(product.get("id")) not in inactive_ids]


def render_catalog_html(products: list[dict[str, Any]]) -> str:
    visible_products = [
        {**product, "url": product_url}
        for product in products
        if str(product.get("title") or "").strip().casefold() != "recomendações"
        and str(product.get("image_url") or "").strip()
        and (product_url := _resolve_public_product_url(product))
    ]
    cards = []
    for index, product in enumerate(visible_products):
        title = html.escape(str(product.get("title") or "Oferta Mercado Livre"))
        url = html.escape(str(product.get("url") or "#"), quote=True)
        image_url = html.escape(str(product["image_url"]).strip(), quote=True)
        price = _price_value(product.get("price"))
        price_label = html.escape(_price_label(product.get("price")))
        created_at = html.escape(str(product.get("created_at") or ""), quote=True)
        image = (
            f'<img src="{image_url}" alt="{title}" loading="lazy" '
            'class="h-48 w-full rounded-lg bg-white object-contain p-2">'
        )
        price_attribute = f'{price:.2f}' if price is not None else ""
        cards.append(
            f'<article class="product-card flex flex-col justify-between rounded-xl border '
            f'border-slate-200 bg-white p-4 shadow-sm" data-index="{index}" '
            f'data-price="{price_attribute}" data-created-at="{created_at}">'
            f'<div>{image}<h2 class="mt-3 line-clamp-3 min-h-[3.75rem] text-sm font-semibold '
            f'text-slate-800">{title}</h2></div>'
            f'<div class="mt-4"><p class="text-lg font-bold text-emerald-700">{price_label}</p>'
            f'<a href="{url}" target="_blank" rel="noopener noreferrer" '
            f'class="mt-2 block rounded-lg bg-amber-400 px-3 py-2 text-center text-sm '
            f'font-semibold text-slate-900 hover:bg-amber-500">Ver Oferta no Mercado Livre</a>'
            "</div></article>"
        )

    updated_at = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Achou Levou Ofertas — Catálogo Afiliado Mercado Livre</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="flex min-h-screen flex-col bg-slate-50 text-slate-900">
  <header class="bg-slate-900 px-4 py-6 text-white">
    <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold">Achou Levou Ofertas</h1>
        <p class="text-sm text-slate-300">Ofertas verificadas no Mercado Livre ({len(visible_products)} produtos)</p>
      </div>
      <nav class="flex gap-4 text-xs text-slate-300">
        <a href="termos-de-servico.html" class="underline hover:text-white">Termos de Serviço</a>
        <a href="politica-de-privacidade.html" class="underline hover:text-white">Política de Privacidade</a>
      </nav>
    </div>
  </header>
  <main class="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
    <p class="mb-5 text-xs text-slate-500">Atualizado em: {updated_at} | Afiliado oficial: <code>ala_izaguirre</code></p>
    <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
      <h2 class="text-lg font-semibold">Recomendações</h2>
      <div class="flex items-center gap-2">
        <label for="catalog-sort" class="text-sm font-medium text-slate-700">Ordenar por</label>
        <select id="catalog-sort" class="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200">
          <option value="relevance">Mais relevantes</option>
          <option value="price-asc">Menor preço</option>
          <option value="price-desc">Maior preço</option>
          <option value="newest">Mais recentes</option>
        </select>
      </div>
    </div>
    <div id="product-grid" class="grid grid-cols-1 gap-5 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
      {"".join(cards) if cards else '<p class="col-span-full rounded-lg bg-white p-8 text-center text-slate-500">Nenhuma oferta disponível no momento.</p>'}
    </div>
  </main>
  <footer class="border-t border-slate-200 bg-slate-100 px-4 py-4 text-center text-xs text-slate-500">
    Achou Levou Ofertas &bull; <a href="termos-de-servico.html" class="underline">Termos de Serviço</a> &bull;
    <a href="politica-de-privacidade.html" class="underline">Política de Privacidade</a>
  </footer>
  <script>
    const sortControl = document.getElementById("catalog-sort");
    const productGrid = document.getElementById("product-grid");
    sortControl.addEventListener("change", () => {{
      const cards = [...productGrid.querySelectorAll(".product-card")];
      const sortBy = sortControl.value;
      cards.sort((a, b) => {{
        const priceA = Number(a.dataset.price);
        const priceB = Number(b.dataset.price);
        const missingPriceA = a.dataset.price === "";
        const missingPriceB = b.dataset.price === "";
        if (sortBy === "price-asc" || sortBy === "price-desc") {{
          if (missingPriceA !== missingPriceB) return missingPriceA ? 1 : -1;
          if (priceA !== priceB) return sortBy === "price-asc" ? priceA - priceB : priceB - priceA;
        }}
        if (sortBy === "newest") {{
          const dateA = Date.parse(a.dataset.createdAt) || 0;
          const dateB = Date.parse(b.dataset.createdAt) || 0;
          if (dateA !== dateB) return dateB - dateA;
        }}
        return Number(a.dataset.index) - Number(b.dataset.index);
      }});
      cards.forEach((card) => productGrid.appendChild(card));
    }});
  </script>
</body>
</html>"""


async def sync_public_catalog() -> dict[str, Any]:
    import httpx

    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GITHUB_TOKEN não configurado; catálogo público não sincronizado")

    products = _load_public_products()
    if not products:
        raise RuntimeError(
            "Catálogo local vazio; catálogo público preservado sem sincronização"
        )

    api_url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/contents/index.html"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "achoulevou-sync",
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        current = await client.get(api_url, headers=headers)
        if current.status_code == 200:
            sha = current.json().get("sha")
        elif current.status_code == 404:
            sha = None
        else:
            current.raise_for_status()

        payload: dict[str, Any] = {
            "message": f"Sync {len(products)} ML products ({datetime.now():%Y-%m-%d %H:%M})",
            "content": base64.b64encode(render_catalog_html(products).encode("utf-8")).decode("ascii"),
            "branch": "main",
        }
        if sha:
            payload["sha"] = sha
        response = await client.put(api_url, json=payload, headers=headers)
        response.raise_for_status()

    return {
        "success": True,
        "products_published": len(products),
        "url": PUBLIC_CATALOG_URL,
    }


async def _sync_after_catalog_changes() -> None:
    import httpx

    global _sync_generation
    while True:
        generation = _sync_generation
        await asyncio.sleep(2)
        if generation != _sync_generation:
            continue
        try:
            result = await sync_public_catalog()
            logger.info("Public product catalog synced: %s products", result["products_published"])
        except (RuntimeError, httpx.HTTPError):
            logger.exception("Failed to sync public product catalog")
        if generation == _sync_generation:
            return


def schedule_public_catalog_sync() -> None:
    """Coalesce rapid catalog mutations into one GitHub Pages update."""
    global _sync_task, _sync_generation
    _sync_generation += 1
    if _sync_task is None or _sync_task.done():
        _sync_task = asyncio.create_task(_sync_after_catalog_changes())
