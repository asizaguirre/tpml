import asyncio
import importlib
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

pytest.importorskip("httpx")

sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

main = importlib.import_module("main")
social_publisher = importlib.import_module("social_publisher")
x_buyer_agent = importlib.import_module("x_buyer_agent")
social_router = importlib.import_module("routers.social")


def test_unified_scan_checks_connected_discovery_channels_without_publishing(monkeypatch):
    async def channel_status():
        return {
            "x_twitter": {"ready": True},
            "bluesky": {"ready": True},
            "threads": {"ready": True},
            "tiktok": {"ready": True},
        }

    async def search_x(**_kwargs):
        return [{
            "tweet_id": "x-1",
            "author": "buyer",
            "text": "Quero comprar",
            "catalog_matched": True,
        }]

    async def process_x(request, _db, api_key):
        assert request.auto_reply is False
        assert api_key == "test-key"
        return {"has_intent": True, "skipped": False}

    async def search_bluesky(**kwargs):
        assert kwargs["auto_reply"] is False
        return {"success": True, "candidates_checked": 4, "verified_matches": 2}

    async def search_threads(**kwargs):
        assert kwargs["db"] is not None
        return {"success": True, "candidates_checked": 3, "verified_matches": 1}

    monkeypatch.setattr(social_publisher, "check_all_channels_status", channel_status)
    monkeypatch.setattr(social_publisher, "scan_bluesky_buyer_intents_ai", search_bluesky)
    monkeypatch.setattr(social_publisher, "scan_threads_buyer_intents_ai", search_threads)
    monkeypatch.setattr(main, "search_x_buyer_intents_real", search_x)
    monkeypatch.setattr(main, "process_x_intent", process_x)

    result = asyncio.run(
        main.scan_registered_social_intents(db=object(), api_key="test-key")
    )

    assert result["total_intents_found"] == 4
    assert result["new_intents"] == 4
    assert {item["channel"] for item in result["scanned_channels"]} == {
        "x_twitter",
        "bluesky",
        "threads",
    }
    assert result["unsupported_channels"] == ["tiktok"]
    assert result["auto_reply"] is False


def test_unified_scan_reports_x_credit_exhaustion_and_continues_bluesky(monkeypatch):
    async def channel_status():
        return {
            "x_twitter": {"ready": True},
            "bluesky": {"ready": True},
            "threads": {"ready": False},
        }

    async def search_x(**_kwargs):
        raise x_buyer_agent.XSearchError("credits_exhausted")

    async def search_bluesky(**_kwargs):
        return {
            "success": True,
            "candidates_checked": 7,
            "intents_found": 2,
            "new_intents": 2,
            "verified_matches": 0,
        }

    monkeypatch.setattr(social_publisher, "check_all_channels_status", channel_status)
    monkeypatch.setattr(social_publisher, "scan_bluesky_buyer_intents_ai", search_bluesky)
    monkeypatch.setattr(main, "search_x_buyer_intents_real", search_x)

    result = asyncio.run(
        main.scan_registered_social_intents(db=object(), api_key="test-key")
    )

    assert result["total_intents_found"] == 2
    assert result["new_intents"] == 2
    assert result["failed_channels"] == [
        {"channel": "x_twitter", "error": "credits_exhausted"}
    ]
    assert [item["channel"] for item in result["scanned_channels"]] == ["bluesky"]


def test_bluesky_persists_verified_intent_without_catalog_match(monkeypatch):
    post = SimpleNamespace(
        uri="at://did:plc:buyer/app.bsky.feed.post/post-1",
        cid="cid-1",
        record=SimpleNamespace(text="Quero comprar uma cafeteira, alguém indica?"),
        author=SimpleNamespace(handle="buyer.bsky.social"),
    )

    class Client:
        def login(self, *_args):
            pass

        @property
        def app(self):
            return SimpleNamespace(
                bsky=SimpleNamespace(
                    feed=SimpleNamespace(
                        search_posts=lambda **_kwargs: SimpleNamespace(posts=[post])
                    )
                )
            )

    class Query:
        def filter(self, *_conditions):
            return self

        def first(self):
            return None

    class Database:
        def __init__(self):
            self.added = []

        def query(self, _model):
            return Query()

        def add(self, item):
            self.added.append(item)

        def commit(self):
            pass

    fake_atproto = ModuleType("atproto")
    fake_atproto.Client = Client
    fake_atproto.models = SimpleNamespace()
    local_llm = importlib.import_module("local_llm")

    async def evaluate(_text):
        return {"real_intent": True, "ai_model": "test"}

    monkeypatch.setitem(sys.modules, "atproto", fake_atproto)
    monkeypatch.setenv("BSKY_HANDLE", "achoulevou.bsky.social")
    monkeypatch.setenv("BSKY_APP_PASSWORD", "test-password")
    monkeypatch.setattr(social_publisher, "load_full_catalog", lambda: [])
    monkeypatch.setattr(social_publisher, "match_catalog_product", lambda *_args: None)
    monkeypatch.setattr(local_llm, "evaluate_buyer_intent", evaluate)

    db = Database()
    result = asyncio.run(
        social_publisher.scan_bluesky_buyer_intents_ai(db=db)
    )

    assert result["intents_found"] == 1
    assert result["verified_matches"] == 0
    assert len(db.added) == 1
    assert db.added[0].recommendation_status == "detected"
    assert db.added[0].affiliate_link is None


def test_dashboard_local_day_starts_at_brazil_midnight():
    now_utc = datetime(2026, 11, 30, 0, 32, tzinfo=timezone.utc)

    day_start = social_router._local_day_start_utc_naive(now_utc)

    assert day_start == datetime(2026, 11, 29, 3, 0)
    assert datetime(2026, 11, 29, 23, 51) >= day_start


def test_threads_scan_uses_public_keyword_search_and_saves_pending_intent(monkeypatch):
    clients = []

    class Response:
        status_code = 200
        is_error = False

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    class Client:
        def __init__(self, **_kwargs):
            self.requests = []
            clients.append(self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def get(self, url, params):
            self.requests.append((url, params))
            if url.endswith("/me"):
                return Response({"id": "threads-user", "username": "achoulevou"})
            return Response({
                "data": [{
                    "id": "thread-1",
                    "text": "Quero comprar smartwatch Galaxy, alguém indica?",
                    "username": "buyer",
                    "permalink": "https://www.threads.com/@buyer/post/thread-1",
                }]
            })

    class Query:
        def filter(self, *_conditions):
            return self

        def first(self):
            return None

    class Database:
        def __init__(self):
            self.added = []

        def query(self, _model):
            return Query()

        def add(self, item):
            self.added.append(item)

        def commit(self):
            pass

    async def evaluate(_text, _product):
        return {"real_intent": True, "product_match": True, "ai_model": "test"}

    async def reply(*_args, **_kwargs):
        return "Resposta preparada para aprovação"

    importlib.import_module("notifier")
    local_llm = importlib.import_module("local_llm")
    monkeypatch.setenv("THREADS_USER_ID", "threads-user")
    monkeypatch.setenv("THREADS_ACCESS_TOKEN", "test-token")
    monkeypatch.setattr(social_publisher.httpx, "AsyncClient", Client)
    monkeypatch.setattr(
        social_publisher,
        "load_full_catalog",
        lambda: [{
            "id": "watch",
            "title": "Smartwatch Galaxy",
            "keywords": ["smartwatch", "galaxy"],
            "url": "https://meli.la/watch",
            "tracking_code": "watch-affiliate",
        }],
    )
    monkeypatch.setattr(local_llm, "evaluate_intent_and_match", evaluate)
    monkeypatch.setattr(local_llm, "generate_natural_reply", reply)
    monkeypatch.setattr(
        importlib.import_module("notifier"),
        "record_event",
        lambda **_kwargs: None,
    )

    db = Database()
    result = asyncio.run(social_publisher.scan_threads_buyer_intents_ai(db=db))

    assert result["verified_matches"] == 1
    assert len(db.added) == 1
    assert db.added[0].channel == "threads"
    assert db.added[0].recommendation_status == "pending"
    assert db.added[0].responded is False
    assert len(clients[0].requests) == 6
    assert clients[0].requests[0][0] == "https://graph.threads.com/v1.0/me"
    assert all(
        url == "https://graph.threads.com/v1.0/keyword_search"
        for url, _params in clients[0].requests[1:]
    )
    assert all(
        params["search_type"] == "RECENT"
        for _url, params in clients[0].requests[1:]
    )


def test_real_x_search_disables_mock_fallback(monkeypatch):
    fallback_values = []

    async def search_recent(_query, *, max_results, allow_mock_fallback):
        fallback_values.append(allow_mock_fallback)
        return []

    async def no_sleep(_delay):
        pass

    monkeypatch.setattr(x_buyer_agent, "build_catalog_search_queries", lambda: ["query"])
    monkeypatch.setattr(x_buyer_agent, "search_x_recent_tweets", search_recent)
    monkeypatch.setattr(x_buyer_agent.asyncio, "sleep", no_sleep)

    asyncio.run(
        x_buyer_agent.search_x_buyer_intents_real(
            max_tweets_per_query=1,
            max_total_tweets=1,
        )
    )

    assert fallback_values == [False]


def test_x_search_surfaces_exhausted_credits_without_mock_results(monkeypatch):
    requests = []

    class Response:
        status_code = 402

        def json(self):
            return {"detail": "credits depleted"}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def get(self, *_args, **_kwargs):
            requests.append(1)
            return Response()

    monkeypatch.setenv("X_BEARER_TOKEN", "test-token")
    monkeypatch.setattr(x_buyer_agent, "load_config", lambda: {})
    monkeypatch.setattr(x_buyer_agent.httpx, "AsyncClient", Client)

    with pytest.raises(x_buyer_agent.XSearchError, match="credits_exhausted"):
        asyncio.run(
            x_buyer_agent.search_x_recent_tweets(
                "quero comprar",
                allow_mock_fallback=False,
            )
        )

    assert len(requests) == 1


def test_x_queries_include_broad_intent_terms(monkeypatch):
    monkeypatch.setattr(
        x_buyer_agent,
        "load_verified_catalog",
        lambda: [{"keywords": ["tênis fila", "cafeteira"]}],
    )

    queries = x_buyer_agent.build_catalog_search_queries()

    assert '"quero comprar"' in queries
    assert '"onde comprar"' in queries
    assert any("tênis fila" in query for query in queries)
    assert len(queries) <= 20


def test_multi_social_cycle_publishes_pending_bluesky_recommendations_when_enabled(monkeypatch):
    local_llm = importlib.import_module("local_llm")
    scan_options = []
    publish_options = []

    async def ollama_status():
        return {"available": True}

    async def channel_status():
        return {"bluesky": {"ready": True}}

    async def scan_bluesky(**kwargs):
        scan_options.append(kwargs)
        return {"success": True, "verified_matches": 0}

    def publish_pending(_db, *, max_replies):
        publish_options.append(max_replies)
        return {"success": True, "attempted": 1, "published": 1, "failed": []}

    monkeypatch.setattr(social_publisher, "sync_catalog_to_db", lambda _db: {})
    monkeypatch.setattr(local_llm, "get_ollama_status", ollama_status)
    monkeypatch.setattr(social_publisher, "check_all_channels_status", channel_status)
    monkeypatch.setattr(social_publisher, "scan_bluesky_buyer_intents_ai", scan_bluesky)
    monkeypatch.setattr(
        social_publisher,
        "publish_pending_bluesky_recommendations",
        publish_pending,
    )

    asyncio.run(
        social_publisher.run_multi_social_automation(
            db=SimpleNamespace(),
            publish_pending_bluesky=True,
            publish_catalog_offer=False,
        )
    )

    assert len(scan_options) == 1
    assert scan_options[0]["auto_reply"] is False
    assert publish_options == [2]


def test_pending_bluesky_recommendation_is_replied_to_and_marked_published(monkeypatch):
    sent = []
    source_uri = "at://did:plc:buyer/app.bsky.feed.post/post-1"
    affiliate_link = "https://meli.la/product?matt_tool=88001558&matt_word=alaizaguirre"
    recommendation = SimpleNamespace(
        id=42,
        tweet_id=source_uri,
        author="buyer.bsky.social",
        outbound="Achei uma boa opção no Mercado Livre.",
        affiliate_link=affiliate_link,
        recommendation_status="pending",
        responded=False,
        responded_at=None,
        response_url=None,
        x_tweet_id=None,
    )

    class Query:
        def filter(self, *_conditions):
            return self

        def order_by(self, *_columns):
            return self

        def limit(self, _limit):
            return self

        def all(self):
            return [recommendation]

        def count(self):
            return 0

    class Database:
        def query(self, _model):
            return Query()

        def commit(self):
            pass

        def rollback(self):
            raise AssertionError("successful publication must not roll back")

    class Client:
        def __init__(self):
            self.app = SimpleNamespace(
                bsky=SimpleNamespace(
                    feed=SimpleNamespace(
                        get_post_thread=lambda **_kwargs: SimpleNamespace(
                            thread=SimpleNamespace(post=SimpleNamespace(cid="cid-1"))
                        )
                    )
                )
            )

        def login(self, *_args):
            pass

        def send_post(self, *, text, reply_to):
            sent.append((text, reply_to))
            return SimpleNamespace(uri="at://did:plc:account/app.bsky.feed.post/reply-1")

    fake_atproto = ModuleType("atproto")
    fake_atproto.Client = Client
    fake_atproto.models = SimpleNamespace(
        ComAtprotoRepoStrongRef=SimpleNamespace(
            Main=lambda **kwargs: SimpleNamespace(**kwargs)
        ),
        AppBskyFeedPost=SimpleNamespace(
            ReplyRef=lambda **kwargs: SimpleNamespace(**kwargs)
        ),
    )
    monkeypatch.setitem(sys.modules, "atproto", fake_atproto)
    monkeypatch.setenv("BSKY_HANDLE", "achoulevou.bsky.social")
    monkeypatch.setenv("BSKY_APP_PASSWORD", "test-password")

    result = social_publisher.publish_pending_bluesky_recommendations(Database())

    assert result == {"success": True, "attempted": 1, "published": 1, "failed": []}
    assert recommendation.recommendation_status == "published"
    assert recommendation.responded is True
    assert recommendation.response_url.endswith("/post/reply-1")
    assert affiliate_link in sent[0][0]
    assert "Link de afiliado." in sent[0][0]
    assert sent[0][1].parent.uri == source_uri
    assert sent[0][1].parent.cid == "cid-1"


def test_scheduled_social_job_enables_pending_bluesky_publication(monkeypatch):
    options = {}
    db = SimpleNamespace(close=lambda: None)

    async def run_automation(**kwargs):
        options.update(kwargs)
        return {"ready_channels": ["bluesky"], "bluesky_recommendations": None}

    monkeypatch.setattr(main, "SessionLocal", lambda: db)
    monkeypatch.setattr(social_publisher, "run_multi_social_automation", run_automation)

    asyncio.run(main.scheduled_multi_social_job())

    assert options == {
        "db": db,
        "auto_reply_bluesky": False,
        "publish_pending_bluesky": True,
        "publish_catalog_offer": True,
    }
