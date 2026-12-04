"""Radar ingestion and enrichment against the canonical database (SQLite double + PostgreSQL)."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pydantic
import pytest
import yaml
from sqlalchemy import func, select

from knowledge_rag.ingestion.youtube import TranscriptUnavailable
from knowledge_rag.jobs import acquire_transcript, claim_job, run_sync, sync_channels
from knowledge_rag.models import Document, Enrichment, Feed, Item, Job, ProviderCall, Video
from knowledge_rag.providers import BudgetExceeded, Providers
from knowledge_rag.radar import enrich_pending, import_library, process_issue, radar_rows

RECENT = datetime.now(UTC) - timedelta(days=1)


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link><guid>{guid}</guid>"
        f"<pubDate>{d.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>"
        f"<description>&lt;p&gt;{desc}&lt;/p&gt;</description></item>"
        for t, link, guid, d, desc in items
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>F</title>{body}</channel></rss>'.encode()


ISSUE = b"""<html><body>
<h3>Headlines</h3>
<h3><a href="https://example.com/a?utm_source=tldr">Agent framework released (3 minute read)</a></h3>
<p>An open source agent framework for robots.</p>
<h3><a href="https://ads.example">Buy (Sponsor)</a></h3><p>ad</p>
<h3><a href="https://example.com/b">New OCR model (2 minute read)</a></h3><p>OCR model details.</p>
</body></html>"""


def write_config(cfg, value):
    cfg.config_file.write_text(yaml.safe_dump(value), encoding="utf-8")


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_feeds_create_items_once_and_queue_issues(factory, cfg):
    write_config(
        cfg,
        {
            "feeds": [
                {"name": "AlphaSignal", "url": "https://alpha.example/feed.xml"},
                {"name": "TLDR AI", "url": "https://tldr.example/rss", "format": "tldr"},
            ]
        },
    )
    old = datetime.now(UTC) - timedelta(days=90)
    feeds = {
        "https://alpha.example/feed.xml": rss(
            ("New robot model", "https://alpha.example/r?utm_source=x", "g1", RECENT, "Robots"),
            ("Old news", "https://alpha.example/old", "g0", old, "old"),
        ),
        "https://tldr.example/rss": rss(
            ("Issue", "https://tldr.example/ai/2026-11-25", "i1", RECENT, "")
        ),
    }

    def fetch(url, max_bytes=0):
        return feeds[url], url, "application/rss+xml"

    run_sync(factory, cfg, fetch=fetch)
    run_sync(factory, cfg, fetch=fetch)
    with factory() as session:
        assert count(session, Feed) == 2
        items = session.scalars(select(Item)).all()
        assert [i.title for i in items] == ["New robot model"]
        assert items[0].url == "https://alpha.example/r"
        assert items[0].state == "new"
        jobs = session.scalars(select(Job).where(Job.kind == "newsletter_issue")).all()
        assert len(jobs) == 1


def test_one_broken_feed_does_not_block_others(factory, cfg):
    write_config(
        cfg,
        {
            "feeds": [
                {"name": "Broken", "url": "https://broken.example/rss"},
                {"name": "Ok", "url": "https://ok.example/rss"},
            ]
        },
    )

    def fetch(url, max_bytes=0):
        if "broken" in url:
            raise httpx.ConnectError("down")
        return rss(("Agent news", "https://ok.example/1", "ok1", RECENT, "x")), url, "xml"

    with pytest.raises(RuntimeError, match="Broken"):
        run_sync(factory, cfg, fetch=fetch)
    with factory() as session:
        assert count(session, Item) == 1
        broken = session.scalar(select(Feed).where(Feed.name == "Broken"))
        assert broken.last_error


def test_newsletter_issue_split_into_story_items(factory, cfg):
    with factory.begin() as session:
        feed = Feed(url="https://tldr.example/rss", name="TLDR AI", kind="tldr")
        session.add(feed)
        session.flush()
        feed_id = str(feed.id)
    payload = {
        "feed_id": feed_id,
        "url": "https://tldr.example/ai/2026-11-25",
        "title": "Issue",
        "published_at": RECENT.isoformat(),
    }

    def fetch(url, max_bytes=0):
        return ISSUE, url, "text/html"

    assert process_issue(factory, cfg, payload, fetch=fetch) == 2
    assert process_issue(factory, cfg, payload, fetch=fetch) == 2
    with factory() as session:
        stories = session.scalars(select(Item).order_by(Item.position)).all()
        assert [s.title for s in stories] == ["Agent framework released", "New OCR model"]
        assert stories[0].url == "https://example.com/a"
        assert "robots" in stories[0].text
        assert count(session, Document) == 1


def test_library_import_reference_only(factory, cfg, tmp_path):
    root = tmp_path / "libri"
    (root / "OCR").mkdir(parents=True)
    (root / "OCR" / "nota.md").write_text(
        "data 10/10/2026\nlink : https://github.com/o/r\n\n# Nota OCR\n\nTesto sulla OCR.",
        encoding="utf-8",
    )
    (root / "README.md").write_text("# Senza data\n\nContenuto.", encoding="utf-8")
    (root / "OCR" / "libro.pdf").write_bytes(b"%PDF-1.4")
    config = {"library": {"enabled": True, "path": str(root)}}
    assert import_library(factory, cfg, config) == {"imported": 2, "skipped": 1}
    assert import_library(factory, cfg, config)["imported"] == 2
    with factory() as session:
        items = {i.title: i for i in session.scalars(select(Item))}
        assert set(items) == {"Nota OCR", "Senza data"}
        assert all(i.state == "reference" for i in items.values())
        assert items["Nota OCR"].url == "https://github.com/o/r"
        assert items["Nota OCR"].published_at is not None
        assert items["Senza data"].published_at is None
        assert count(session, Document) == 2


def anthropic_cfg(cfg, **extra):
    return cfg.model_copy(
        update={
            "llm_provider": "anthropic",
            "llm_model": "claude-haiku-5-5",
            "anthropic_api_key": pydantic.SecretStr("test-key"),
            "monthly_budget_eur": 1.0,
            **extra,
        }
    )


def anthropic_handler(requests, relevance=0.9):
    def handler(request):
        requests.append(json.loads(request.content))
        assert request.headers["x-api-key"] == "test-key"
        assert request.url.path == "/v1/messages"
        output = {
            "summary_it": "Rilasciato un framework per agenti.",
            "novelty": "announcement",
            "topics": ["agenti"],
            "entities": [{"name": "Framework", "type": "library", "url": None}],
            "main_entity": "Framework",
            "relevance": relevance,
            "relevance_reason": "Riguarda gli agenti.",
        }
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": json.dumps(output)}],
                "usage": {"input_tokens": 1500, "output_tokens": 200},
            },
        )

    return handler


def seed_items(factory, cfg, titles):
    from knowledge_rag.radar import ensure_item
    from knowledge_rag.storage import save_document

    with factory.begin() as session:
        for title in titles:
            document, _ = save_document(
                session,
                cfg,
                {
                    "source_key": f"rss:{title}",
                    "source_type": "rss_article",
                    "title": title,
                    "url": "https://example.com/" + title.replace(" ", "-"),
                    "text": f"{title}. An agent framework for robots with many details." * 3,
                },
            )
            ensure_item(
                session,
                document,
                "article",
                f"doc:{document.id}",
                title=title,
                url=document.url,
                source_name="Feed",
                published_at=RECENT,
            )


def test_enrichment_records_cost_and_never_pays_twice(factory, cfg):
    cfg = anthropic_cfg(cfg)
    seed_items(factory, cfg, ["Agent framework", "Cooking pasta"])
    config = {"interests": {"keywords": ["agent"], "exclude": ["pasta"]}}
    requests = []
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler(requests))) as client:
        providers = Providers(cfg, factory, client)
        assert enrich_pending(factory, cfg, providers, config)["enriched"] == 1
        assert enrich_pending(factory, cfg, providers, config)["enriched"] == 0
    assert len(requests) == 1
    assert requests[0]["model"] == "claude-haiku-5-5"
    assert "<fonte>" in requests[0]["messages"][0]["content"]
    with factory() as session:
        states = {i.title: i.state for i in session.scalars(select(Item))}
        assert states == {"Agent framework": "enriched", "Cooking pasta": "filtered"}
        call = session.scalar(select(ProviderCall))
        # 1500 input + 200 output tokens on Haiku 5.5 at 1 USD = 1 EUR.
        assert call.cost_eur == pytest.approx((1500 * 0.10 + 200 * 0.50) / 1_000_000)
        assert call.purpose == "enrichment"
        enrichment = session.scalar(select(Enrichment))
        assert enrichment.novelty == "announcement" and enrichment.relevance == 0.9
        assert radar_rows(session, days=7, min_relevance=0.5)


def test_thinking_and_effort_are_sent_only_when_configured(factory, cfg):
    requests = []
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler(requests))) as client:
        Providers(anthropic_cfg(cfg), factory, client).anthropic("claude-haiku-5-5", "s", "a")
        tuned = anthropic_cfg(cfg, anthropic_thinking="disabled", anthropic_effort="low")
        Providers(tuned, factory, client).anthropic("claude-haiku-5-5", "s", "b")
    assert "thinking" not in requests[0] and "output_config" not in requests[0]
    assert requests[1]["thinking"] == {"type": "disabled"}
    assert requests[1]["output_config"] == {"effort": "low"}


def test_monthly_budget_stops_enrichment_without_losing_items(factory, cfg):
    cfg = anthropic_cfg(cfg, monthly_budget_eur=0.000001)
    seed_items(factory, cfg, ["Agent one"])
    requests = []
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler(requests))) as client:
        result = enrich_pending(factory, cfg, Providers(cfg, factory, client), {})
    assert result["enriched"] == 0 and "budget" in result["stopped"].casefold()
    assert requests == []
    with factory() as session:
        assert session.scalar(select(Item)).state == "new"


def test_no_allowance_means_no_paid_calls(factory, cfg):
    cfg = anthropic_cfg(cfg, monthly_budget_eur=0)
    with pytest.raises(BudgetExceeded):
        Providers(cfg, factory).anthropic("claude-haiku-5-5", "s", "u")


def test_retryable_provider_error_keeps_item_queued(factory, cfg):
    cfg = anthropic_cfg(cfg)
    seed_items(factory, cfg, ["Agent two"])
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(529))) as client:
        result = enrich_pending(factory, cfg, Providers(cfg, factory, client), {})
    assert result["enriched"] == 0
    with factory() as session:
        assert session.scalar(select(Item)).state == "new"
        call = session.scalar(select(ProviderCall))
        assert call.state == "retryable" and call.cost_eur == 0
    requests = []
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler(requests))) as client:
        assert enrich_pending(factory, cfg, Providers(cfg, factory, client), {})["enriched"] == 1


class FakeMetadata:
    def __init__(self, videos):
        self._videos, self.calls = videos, []

    def resolve_channel(self, reference):
        return {"id": "UCtest", "name": "Canale Test", "playlist": "UUtest"}

    def videos(self, playlist, days=30, max_initial=10, initial=False):
        self.calls.append({"days": days, "max_initial": max_initial, "initial": initial})
        yield from self._videos

    def close(self):
        pass


def video(vid, published):
    return {
        "youtube_video_id": vid,
        "title": f"Video {vid}",
        "description": "Descrizione con https://github.com/o/r",
        "published_at": published,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "is_live": False,
        "duration": "PT10M",
    }


def test_channel_since_replaces_initial_window(factory, cfg):
    write_config(cfg, {"channels": [{"reference": "UCtest", "since": "2026-01-01"}]})
    meta = FakeMetadata(
        [
            video("aaaaaaaaaaa", datetime(2026, 3, 1, tzinfo=UTC)),
            video("bbbbbbbbbbb", datetime(2025, 12, 20, tzinfo=UTC)),
        ]
    )
    sync_channels(factory, cfg, meta)
    assert meta.calls[0]["max_initial"] == 0
    assert meta.calls[0]["days"] >= (datetime.now(UTC) - datetime(2026, 1, 1, tzinfo=UTC)).days
    with factory() as session:
        assert [v.youtube_video_id for v in session.scalars(select(Video))] == ["aaaaaaaaaaa"]


class NoTranscript:
    def fetch(self, video_id, languages):
        raise TranscriptUnavailable("no_transcript", "none")


class WithTranscript:
    def fetch(self, video_id, languages):
        return {
            "segments": [{"text": "Parliamo di agenti AI.", "start": 0.0, "duration": 4.0}],
            "metadata": {"language": "it", "track_type": "auto", "provider": "fixture"},
        }


def test_video_item_uses_description_then_transcript(factory, cfg):
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("ccccccccccc", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())
    with factory() as session:
        item = session.scalar(select(Item))
        assert item.kind == "video" and "Descrizione" in item.text
        assert item.source_name == "Canale Test"
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
    with factory() as session:
        item = session.scalar(select(Item))
        assert item.text is None and item.state == "new"
        assert count(session, Item) == 1


def test_sync_job_still_claimable(factory, cfg):
    from knowledge_rag.jobs import enqueue_sync

    with factory.begin() as session:
        enqueue_sync(session, cfg)
    assert claim_job(factory, cfg)["kind"] == "sync"
