import sys
from datetime import datetime
from types import ModuleType, SimpleNamespace

from apps.api.public_catalog import _price_value, render_catalog_html
from apps.api.public_catalog import _load_public_products


def test_catalog_has_mercado_livre_sort_options_and_preserves_relevance_order():
    html = render_catalog_html(
        [
            {
                "title": "Oferta mais cara",
                "url": "https://example.com/1",
                "image_url": "https://example.com/1.jpg",
                "price": 199.9,
            },
            {
                "title": "Oferta mais barata",
                "url": "https://example.com/2",
                "image_url": "https://example.com/2.jpg",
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
                "url": "https://example.com",
                "image_url": "https://example.com/photo.jpg",
                "price": 189.9,
            }
        ]
    )

    assert "&lt;Produto &quot;especial&quot;&gt;" in html
    assert "R$ 189,90" in html


def test_price_value_accepts_brazilian_currency_format():
    assert _price_value("R$ 1.234,56") == 1234.56


def test_catalog_excludes_recommendations_placeholder_and_products_without_images():
    html = render_catalog_html(
        [
            {
                "title": "Produto com foto",
                "url": "https://example.com/photo",
                "image_url": "https://example.com/photo.jpg",
            },
            {
                "title": "recomendações",
                "url": "https://example.com/recommendations",
                "image_url": "https://example.com/recommendations.jpg",
            },
            {"title": "Produto sem foto", "url": "https://example.com/no-photo"},
        ]
    )

    assert 'class="product-card ' in html
    assert html.count('class="product-card ') == 1
    assert "Produto com foto" in html
    assert "recomendações" not in html
    assert "Produto sem foto" not in html
    assert "(1 produtos)" in html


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
