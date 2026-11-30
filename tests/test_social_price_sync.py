import sys
from types import ModuleType, SimpleNamespace

import pytest

pytest.importorskip("httpx")

from apps.api import public_catalog, social_publisher


def test_catalog_sync_corrects_existing_decimal_price_and_commission(monkeypatch):
    class Offer:
        offer_id = None

    existing = SimpleNamespace(
        offer_id="fila",
        title="",
        affiliate_link="",
        image_url="",
        price=9987.0,
        original_price=9987.0,
        commission=1198.44,
        status="active",
        updated_at=None,
    )

    class Query:
        def filter(self, _condition):
            return self

        def first(self):
            return existing

    class Database:
        def query(self, _model):
            return Query()

        def commit(self):
            pass

    main_module = ModuleType("main")
    main_module.Offer = Offer
    monkeypatch.setitem(sys.modules, "main", main_module)
    monkeypatch.setitem(sys.modules, "public_catalog", public_catalog)
    monkeypatch.setattr(
        social_publisher,
        "load_full_catalog",
        lambda: [{"id": "fila", "title": "Tênis Fila", "url": "https://meli.la/fila", "price": 99.87}],
    )

    result = social_publisher.sync_catalog_to_db(Database())

    assert result["updated"] == 1
    assert existing.price == 99.87
    assert existing.original_price == 99.87
    assert existing.commission == 11.98
