import asyncio
import sys
from datetime import datetime
from types import ModuleType, SimpleNamespace

import pytest

from apps.api.public_catalog import (
    _load_public_products,
    _price_value,
    _resolve_public_product_url,
    render_catalog_html,
    sync_public_catalog,
)


def test_catalog_has_mercado_livre_sort_options_and_preserves_relevance_order():
    html = render_catalog_html(
        [
            {
                "title": "Oferta mais cara",
                "url": "https://www.mercadolivre.com.br/p/MLB111111111",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB111111111_202611-P.webp",
                "price": 199.9,
            },
            {
                "title": "Oferta mais barata",
                "url": "https://www.mercadolivre.com.br/p/MLB222222222",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB222222222_202611-P.webp",
                "price": 29.9,
            },
        ]
    )

    assert '<option value="relevance">Mais relevantes</option>' in html
    assert '<option value="price-asc">Menor preço</option>' in html
    assert '<option value="price-desc">Maior preço</option>' in html
    assert '<option value="newest">Mais recentes</option>' in html
    assert html.index("Oferta mais cara") < html.index("Oferta mais barata")
    assert 'data-price="199.90"' in html
    assert 'data-price="29.90"' in html


def test_catalog_escapes_product_content_and_formats_prices():
    html = render_catalog_html(
        [
            {
                "title": '<Produto "especial">',
                "url": "https://www.mercadolivre.com.br/p/MLB333333333",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB333333333_202611-P.webp",
                "price": 189.9,
            }
        ]
    )

    assert "&lt;Produto &quot;especial&quot;&gt;" in html
    assert "R$ 189,90" in html


def test_price_value_accepts_brazilian_currency_format():
    assert _price_value("R$ 1.234,56") == 1234.56


def test_catalog_rewrites_non_marketplace_hosts_to_the_canonical_domain():
    url = _resolve_public_product_url(
        {
            "url": "https://notmercadolivre.com.br/p/MLB888888888",
            "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB888888888_202611-P.webp",
        }
    )

    assert url == "https://www.mercadolivre.com.br/p/MLB888888888"


def test_catalog_excludes_recommendations_placeholder_and_products_without_images():
    html = render_catalog_html(
        [
            {
                "title": "Produto com foto",
                "url": "https://meli.la/short?matt_tool=88001558&matt_word=alaizaguirre",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB444444444_202611-P.webp",
            },
            {
                "title": "recomendações",
                "url": "https://www.mercadolivre.com.br/p/MLB555555555",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB555555555_202611-P.webp",
            },
            {"title": "Produto sem foto", "url": "https://example.com/no-photo"},
            {
                "title": "Imagem de outro produto",
                "url": "https://www.mercadolivre.com.br/p/MLB666666666",
                "image_url": "https://http2.mlstatic.com/D_NQ_NP_1-MLB777777777_202611-P.webp",
            },
        ]
    )

    assert 'class="product-card ' in html
    assert html.count('class="product-card ') == 1
    assert "Produto com foto" in html
    assert "recomendações" not in html
    assert "Produto sem foto" not in html
    assert "Imagem de outro produto" not in html
    assert "(1 produtos)" in html
    assert (
        'href="https://www.mercadolivre.com.br/p/MLB444444444'
        '?matt_tool=88001558&amp;matt_word=alaizaguirre"'
    ) in html


def test_public_catalog_includes_new_database_offers_and_removes_inactive_ones(monkeypatch):
    class Offer:
        pass

    offers = [
        SimpleNamespace(
            offer_id="new",
            status="active",
            title="New offer",
            affiliate_link="https://example.com/new",
            product_url="",
            image_url="",
            price=25.0,
            created_at=datetime(2026, 11, 29),
        ),
        SimpleNamespace(
            offer_id="removed",
            status="inactive",
            title="Removed offer",
            affiliate_link="https://example.com/removed",
            product_url="",
            image_url="",
            price=20.0,
            created_at=datetime(2026, 11, 28),
        ),
    ]
    db = SimpleNamespace(query=lambda _: SimpleNamespace(all=lambda: offers), close=lambda: None)
    main_module = ModuleType("main")
    main_module.Offer = Offer
    main_module.SessionLocal = lambda: db
    publisher_module = ModuleType("social_publisher")
    publisher_module.ensure_affiliate_url = lambda url: url
    publisher_module.load_full_catalog = lambda: [
        {"id": "existing", "title": "Existing offer", "url": "https://example.com/existing"},
        {"id": "removed", "title": "Removed offer", "url": "https://example.com/removed"},
    ]
    monkeypatch.setitem(sys.modules, "main", main_module)
    monkeypatch.setitem(sys.modules, "social_publisher", publisher_module)

    products = _load_public_products()

    assert [product["id"] for product in products] == ["existing", "new"]


def test_sync_preserves_published_catalog_when_local_source_is_empty(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setattr("apps.api.public_catalog._load_public_products", lambda: [])
    monkeypatch.setitem(sys.modules, "httpx", ModuleType("httpx"))

    with pytest.raises(RuntimeError, match="Catálogo local vazio"):
        asyncio.run(sync_public_catalog())
