"""Radar ingestion and enrichment against the canonical database (SQLite double + PostgreSQL)."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pydantic
import pytest
import yaml
from sqlalchemy import func, select

from knowledge_rag.ingestion.youtube import TranscriptUnavailable
from knowledge_rag.jobs import acquire_transcript, claim_job, run_sync, sync_channels
from knowledge_rag.models import (
    Document,
    Enrichment,
    Feed,
    Item,
    Job,
    JobStep,
    ProviderCall,
    Version,
    Video,
)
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


def test_title_only_feed_reads_the_article_once(factory, cfg):
    from knowledge_rag.jobs import enqueue
    from knowledge_rag.radar import sync_feeds

    config = {
        "feeds": [{"name": "HF blog", "url": "https://hf.example/feed", "fetch_article": True}]
    }
    body = rss(("Agents that wake up", "https://hf.example/blog/cuga", "hf1", RECENT, ""))
    reads = []

    def read(url):
        reads.append(url)
        return {"text": "Full article about CUGA agents. " * 30}

    for _ in range(2):
        sync_feeds(
            factory,
            cfg,
            config,
            fetch=lambda url, max_bytes=0: (body, url, "xml"),
            enqueue=enqueue,
            read=read,
        )
    assert reads == ["https://hf.example/blog/cuga"]
    with factory() as session:
        item = session.scalar(select(Item))
        version = session.get(Version, session.get(Document, item.document_id).active_version_id)
        assert "Full article about CUGA" in version.corrected_text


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
    result = import_library(factory, cfg, config)
    assert (result["imported"], result["skipped"]) == (2, 1)
    assert [p.split(":")[0] for p in result["problems"]] == ["OCR/libro.pdf"]
    assert import_library(factory, cfg, config)["imported"] == 2
    with factory() as session:
        items = {i.title: i for i in session.scalars(select(Item))}
        assert set(items) == {"Nota OCR", "Senza data"}
        assert all(i.state == "reference" for i in items.values())
        assert items["Nota OCR"].url == "https://github.com/o/r"
        assert items["Nota OCR"].published_at is not None
        assert items["Senza data"].published_at is None
        assert count(session, Document) == 2


def make_pdf(*pages):
    """Minimal valid PDF, one text line per page (no PDF library needed to write it)."""
    count_pages = len(pages)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids ["
        + b" ".join(f"{3 + 2 * i} 0 R".encode() for i in range(count_pages))
        + f"] /Count {count_pages} >>".encode(),
    ]
    font = 3 + 2 * count_pages
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R"
            f" /Resources << /Font << /F1 {font} 0 R >> >> >>".encode()
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def test_library_imports_pdf_text_once(factory, cfg, tmp_path, monkeypatch):
    import knowledge_rag.radar as radar

    root = tmp_path / "libri"
    (root / "rag").mkdir(parents=True)
    pdf = root / "rag" / "Mastering RAG.pdf"
    pdf.write_bytes(make_pdf("Retrieval augmented generation", "Chunking strategies"))
    (root / "rag" / "scan.pdf").write_bytes(make_pdf("", ""))
    config = {"library": {"enabled": True, "path": str(root)}}

    result = import_library(factory, cfg, config)
    assert (result["imported"], result["unchanged"]) == (1, 0)
    assert result["problems"] == ["rag/scan.pdf: nessun testo (scansione?)"]
    with factory() as session:
        item = session.scalar(select(Item))
        assert (item.title, item.kind, item.state) == ("Mastering RAG", "library", "reference")
        document = session.get(Document, item.document_id)
        assert document.source_type == "library_pdf"
        version = session.get(Version, document.active_version_id)
        assert "Chunking strategies" in version.corrected_text
        assert version.metadata_json["pages"] == 2

    # Same book again: no second extraction (a scan without text is cheap and is re-checked).
    def pages(path):
        if path.name != "scan.pdf":
            pytest.fail(f"re-extracted {path.name}")
        return []

    monkeypatch.setattr(radar, "pdf_pages", pages)
    assert import_library(factory, cfg, config)["unchanged"] == 1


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


def test_thinking_of_one_call(factory, cfg):
    """thinking=None (default) keeps ANTHROPIC_THINKING, so the request and its cache key are
    the same as before; thinking="" sends no thinking field (claude-sonnet-5-5 rejects
    "disabled"); any other value is sent instead of ANTHROPIC_THINKING."""
    from knowledge_rag.processing import fingerprint

    requests = []
    tuned = anthropic_cfg(cfg, anthropic_thinking="disabled", anthropic_effort="low")
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler(requests))) as client:
        providers = Providers(tuned, factory, client)
        providers.anthropic("claude-haiku-5-5", "s", "a")
        # The same request: from the cache, whichever way it is asked.
        providers.anthropic("claude-haiku-5-5", "s", "a", thinking=None)
        providers.complete("s", "a")
        providers.complete("s", "a", thinking=None)
        assert len(requests) == 1
        providers.anthropic("claude-sonnet-5-5", "s", "b", thinking="")
        providers.complete("s", "c", model="claude-sonnet-5-5", thinking="")
        providers.complete("s", "d", thinking="adaptive")
        plain = Providers(anthropic_cfg(cfg), factory, client)
        plain.complete("s", "e", thinking=None)
    today = {
        "model": "claude-haiku-5-5",
        "max_tokens": 800,
        "system": "s",
        "messages": [{"role": "user", "content": "a"}],
        "thinking": {"type": "disabled"},
        "output_config": {"effort": "low"},
    }
    assert requests[0] == today
    for request in requests[1:3]:
        assert "thinking" not in request and request["model"] == "claude-sonnet-5-5"
        assert request["output_config"] == {"effort": "low"}  # effort is not touched
    assert requests[3]["thinking"] == {"type": "adaptive"}
    assert "thinking" not in requests[4] and "output_config" not in requests[4]
    with factory() as session:
        keys = set(session.scalars(select(ProviderCall.cache_key)))
    assert len(keys) == 5
    assert fingerprint(["anthropic", "chat", "claude-haiku-5-5", today]) in keys


def test_openai_compatible_calls_ignore_thinking(factory, cfg):
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            },
        )

    openai = cfg.model_copy(
        update={
            "llm_provider": "openai-compatible",
            "llm_model": "claude-haiku-5-5",  # any model with a price
            "provider_api_key": pydantic.SecretStr("test-key"),
            "anthropic_thinking": "disabled",
            "monthly_budget_eur": 1.0,
        }
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert Providers(openai, factory, client).complete("s", "u", thinking="") == "ok"
    assert requests == [
        {
            "model": "claude-haiku-5-5",
            "max_tokens": 800,
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        }
    ]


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


@pytest.mark.parametrize(
    "status, state",
    [
        (400, "retryable"),
        (401, "retryable"),
        (403, "retryable"),
        (404, "retryable"),
        (413, "failed"),
        (422, "failed"),
    ],
)
def test_refused_request_is_released_other_http_errors_stay_failed(factory, cfg, status, state):
    """400/401/403/404 refuse the request itself: not processed, not billed, so the call is
    released like a retryable one (cost 0) and sent again later; the error still goes up as
    ProviderHTTPError. Any other non-retryable status keeps the estimate and blocks the
    request until reviewed."""
    from knowledge_rag.providers import ProviderCallFailed, ProviderHTTPError

    cfg = anthropic_cfg(cfg)
    sent = []

    def handler(request):
        sent.append(1)
        return httpx.Response(status, json={"error": {"type": "invalid_request_error"}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        providers = Providers(cfg, factory, client)
        with pytest.raises(ProviderHTTPError) as raised:
            providers.complete("s", "u")
        assert raised.value.status_code == status
        assert raised.value.request_error is (state == "retryable")
        with factory() as session:
            call = session.scalar(select(ProviderCall))
            assert call.state == state and (call.cost_eur == 0) is (state == "retryable")
        if state == "retryable":
            with pytest.raises(ProviderHTTPError):
                providers.complete("s", "u")  # sent again
        else:
            with pytest.raises(ProviderCallFailed):
                providers.complete("s", "u")  # not sent
    assert len(sent) == (2 if state == "retryable" else 1)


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


def test_transcript_analysis_replaces_description_analysis(factory, cfg):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("ddddddddddd", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    config = {"enrichment": {"min_chars": 0}}
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([], 0.3))) as client:
        assert enrich_pending(factory, cfg, Providers(cfg, factory, client), config)["enriched"]
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([], 0.8))) as client:
        assert enrich_pending(factory, cfg, Providers(cfg, factory, client), config)["enriched"]
    with factory() as session:
        enrichment = session.scalar(select(Enrichment))
        document = session.scalar(select(Document))
        assert count(session, Enrichment) == 1
        # The analysis of the transcript replaced the one of the description.
        assert enrichment.relevance == 0.8
        assert enrichment.version_id == document.active_version_id is not None
        assert len(radar_rows(session, days=7, min_relevance=0.5)) == 1


def test_radar_rows_keep_only_the_latest_analysis(factory, cfg):
    seed_items(factory, cfg, ["Agent framework"])
    with factory.begin() as session:
        item = session.scalar(select(Item))
        for model, relevance, age in (("old-model", 0.9, 2), ("new-model", 0.2, 1)):
            session.add(
                Enrichment(
                    item_id=item.id,
                    summary=model,
                    novelty="update",
                    relevance=relevance,
                    model=model,
                    prompt_version="v",
                    created_at=datetime.now(UTC) - timedelta(hours=age),
                )
            )
    with factory() as session:
        rows = radar_rows(session, days=7)
        assert [e.summary for _, e in rows] == ["new-model"]
        # The relevance filter applies to the latest analysis, not to an older one.
        assert radar_rows(session, days=7, min_relevance=0.5) == []
        assert len(radar_rows(session, days=7, include_unenriched=True)) == 1


class Blocked:
    def fetch(self, video_id, languages):
        raise TranscriptUnavailable("blocked", "YouTube blocked this IP/request")


class FakeWhisper:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def fetch(self, video_url, languages=None):
        self.calls.append(video_url)
        if self.error:
            raise TranscriptUnavailable(*self.error)
        return {
            "segments": [{"text": "Trascritto in locale.", "start": 0.0, "duration": 3.0}],
            "metadata": {"language": "it", "track_type": "whisper", "provider": "fake"},
        }


def first_requests_done(factory):
    """The first caption job queued by the sync has run (the tests call acquire directly)."""
    with factory.begin() as session:
        for job in session.scalars(select(Job).where(Job.kind == "transcript")):
            job.state = "done"


def blocked_video(factory, cfg, config):
    write_config(cfg, {"channels": [{"reference": "UCtest"}], **config})
    sync_channels(factory, cfg, FakeMetadata([video("ddddddddddd", RECENT)]))
    first_requests_done(factory)
    with factory() as session:
        return str(session.scalar(select(Video)).id)


def test_next_retry_delay_grows_then_stops():
    from knowledge_rag.jobs import RETRY_DEFAULTS, next_retry_at

    base = datetime(2026, 12, 9, tzinfo=UTC)
    hours = [
        (next_retry_at(n, RETRY_DEFAULTS, base) - base).total_seconds() / 3600 for n in range(1, 6)
    ]
    assert hours == [6, 12, 24, 48, 48]
    assert next_retry_at(6, RETRY_DEFAULTS, base) is None


def test_blocked_video_is_retried_after_pause(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        assert (blocked.acquisition_status, blocked.transcript_attempts) == ("blocked", 1)
        assert blocked.next_retry_at is not None
    config = {}
    start = datetime.now(UTC)
    # Inside the 3-hour pause after the latest block: nothing is retried.
    assert retry_transcripts(factory, cfg, config, start + timedelta(hours=1))["retry"] == 0
    # Pause over, but this video's own delay (6 hours) is not.
    assert retry_transcripts(factory, cfg, config, start + timedelta(hours=4))["retry"] == 0
    assert retry_transcripts(factory, cfg, config, start + timedelta(hours=7))["retry"] == 1
    with factory() as session:
        keys = [j.dedupe_key for j in session.scalars(select(Job).where(Job.kind == "transcript"))]
        assert any(key.startswith(f"transcript:{video_id}:1:") for key in keys)
        # Kept until the job has a result: queuing again finds the same job.
        assert session.get(Video, uuid.UUID(video_id)).next_retry_at is not None
    assert retry_transcripts(factory, cfg, config, start + timedelta(hours=7))["retry"] == 0
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
    with factory() as session:
        ready = session.get(Video, uuid.UUID(video_id))
        assert (ready.acquisition_status, ready.transcript_attempts) == ("ready", 2)
        assert ready.next_retry_at is None
        item = session.scalar(select(Item))
        assert item.text is None and item.state == "new"


def test_retry_round_stops_after_a_new_block(factory, cfg):
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(
        factory,
        cfg,
        FakeMetadata([video("eeeeeeeeeee", RECENT), video("fffffffffff", RECENT)]),
    )
    with factory() as session:
        first, second = [str(v.id) for v in session.scalars(select(Video).order_by(Video.url))]
    acquire_transcript(factory, cfg, first, provider=Blocked())
    age(factory, first, hours=4)  # outside the pause: the second video may ask YouTube
    acquire_transcript(factory, cfg, second, provider=Blocked())

    # A retry of `first` right after `second` was blocked: postponed, attempt not counted.
    acquire_transcript(factory, cfg, first, provider=MustNotCall())
    with factory() as session:
        postponed = session.get(Video, uuid.UUID(first))
        assert postponed.transcript_attempts == 1
        assert postponed.next_retry_at is not None


class MustNotCall:
    def fetch(self, video_id, languages):
        pytest.fail("YouTube called during the pause after a block")


def age(factory, video_id, hours, due_in=None):
    """Move a video's latest block (and optionally its next retry) into the past."""
    with factory.begin() as session:
        moved = session.get(Video, uuid.UUID(video_id))
        moved.last_attempt_at = datetime.now(UTC) - timedelta(hours=hours)
        moved.last_blocked_at = moved.last_attempt_at
        if due_in is not None:
            moved.next_retry_at = datetime.now(UTC) + timedelta(hours=due_in)


def two_videos(factory, cfg, config=None):
    write_config(cfg, {"channels": [{"reference": "UCtest"}], **(config or {})})
    sync_channels(
        factory,
        cfg,
        FakeMetadata([video("eeeeeeeeeee", RECENT), video("fffffffffff", RECENT)]),
    )
    first_requests_done(factory)
    with factory() as session:
        return [str(v.id) for v in session.scalars(select(Video).order_by(Video.url))]


def test_postponed_retry_is_queued_again_after_the_pause(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    age(factory, first, hours=10, due_in=-1)
    assert retry_transcripts(factory, cfg, {})["retry"] == 1
    acquire_transcript(factory, cfg, second, provider=Blocked())
    # The queued retry of `first` runs right after `second` was blocked: postponed.
    acquire_transcript(factory, cfg, first, provider=MustNotCall())
    with factory.begin() as session:
        for job in session.scalars(select(Job).where(Job.kind == "transcript")):
            job.state = "done"
        postponed = session.get(Video, uuid.UUID(first))
        assert postponed.transcript_attempts == 1 and postponed.next_retry_at is not None
        due = postponed.next_retry_at
    later = due.replace(tzinfo=due.tzinfo or UTC) + timedelta(minutes=1)
    # Same attempt count as the finished job, but a new job: the video is not forgotten.
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 1
    with factory() as session:
        keys = {
            j.dedupe_key
            for j in session.scalars(select(Job).where(Job.kind == "transcript"))
            if j.dedupe_key.startswith(f"transcript:{first}:1:")
        }
        assert len(keys) == 2
        pending = session.scalars(
            select(Job).where(Job.state == "pending", Job.kind == "transcript")
        ).all()
        assert [j.payload for j in pending] == [{"video_id": first}]


def test_new_video_waits_for_the_pause_after_a_block(factory, cfg):
    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    acquire_transcript(factory, cfg, second, provider=MustNotCall())
    with factory() as session:
        waiting = session.get(Video, uuid.UUID(second))
        # Never asked: "postponed", not "blocked", and no block time of its own.
        assert (waiting.acquisition_status, waiting.transcript_attempts) == ("postponed", 0)
        assert waiting.last_blocked_at is None
        assert waiting.next_retry_at is not None and waiting.last_attempt_at is None
        # The radar still sees it through title and description.
        document = session.scalar(select(Document).where(Document.video_id == waiting.id))
        item = session.scalar(select(Item).where(Item.document_id == document.id))
        assert "Descrizione" in item.text


def test_caption_retry_does_nothing_once_whisper_transcribed(factory, cfg):
    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall())
    with factory() as session:
        ready = session.get(Video, uuid.UUID(video_id))
        assert (ready.acquisition_status, ready.transcript_attempts) == ("ready", 1)


def test_retry_round_counts_only_new_whisper_jobs(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())  # queues Whisper itself
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0
    with factory.begin() as session:
        session.execute(Job.__table__.delete().where(Job.kind == "whisper"))
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0


def test_whisper_job_only_for_transcriber_service(factory, cfg):
    config = {"whisper": {"enabled": True, "after_attempts": 2}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory() as session:
        assert not session.scalars(select(Job).where(Job.kind == "whisper")).all()
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory() as session:
        assert len(session.scalars(select(Job).where(Job.kind == "whisper")).all()) == 1
    # The normal worker never takes Whisper jobs; the transcriber takes only those.
    while claimed := claim_job(factory, cfg):
        assert claimed["kind"] != "whisper"
    assert claim_job(factory, cfg, only=("whisper",))["kind"] == "whisper"

    with pytest.raises(RuntimeError, match="Whisper"):
        acquire_transcript(
            factory, cfg, video_id, provider=FakeWhisper(("whisper_error", "giù")), source="whisper"
        )
    with factory() as session:
        failed = session.get(Video, uuid.UUID(video_id))
        assert failed.acquisition_status == "blocked" and failed.last_error.startswith("Whisper")
    whisper = FakeWhisper()
    acquire_transcript(factory, cfg, video_id, provider=whisper, source="whisper")
    assert whisper.calls == ["https://www.youtube.com/watch?v=ddddddddddd"]
    with factory() as session:
        assert session.get(Video, uuid.UUID(video_id)).acquisition_status == "ready"
        document = session.scalar(select(Document).where(Document.video_id == uuid.UUID(video_id)))
        version = session.get(Version, document.active_version_id)
        assert version.metadata_json["track_type"] == "whisper"
        assert "Trascritto in locale" in version.corrected_text
    # A second Whisper job for a video that is ready does nothing.
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(("x", "y")), source="whisper")


def test_sync_job_still_claimable(factory, cfg):
    from knowledge_rag.jobs import enqueue_sync

    with factory.begin() as session:
        enqueue_sync(session, cfg)
    assert claim_job(factory, cfg)["kind"] == "sync"


def test_digest_keeps_items_waiting_for_a_new_analysis(factory, cfg):
    from knowledge_rag.weekly import week_items

    seed_items(factory, cfg, ["Agent framework"])
    with factory.begin() as session:
        item = session.scalar(select(Item))
        item.published_at = datetime(2026, 12, 2, 12, tzinfo=UTC)  # Wednesday of 2026-W49
        session.add(
            Enrichment(
                item_id=item.id,
                summary="s",
                novelty="update",
                relevance=0.7,
                model="m",
                prompt_version="v",
            )
        )
    for state, kept in (("enriched", True), ("new", True), ("error", True), ("filtered", False)):
        with factory.begin() as session:
            session.scalar(select(Item)).state = state
        with factory() as session:
            assert bool(week_items(session, "2026-W49")) is kept, state


def test_whisper_text_does_not_replace_a_better_text_that_arrived_meanwhile(factory, cfg):
    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())

    class CaptionsArriveDuringWhisper(FakeWhisper):
        def fetch(self, video_url, languages=None):
            # While Whisper works (minutes), human captions arrive: a better text.
            acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
            return super().fetch(video_url, languages)

    acquire_transcript(
        factory, cfg, video_id, provider=CaptionsArriveDuringWhisper(), source="whisper"
    )
    assert active_track(factory, video_id) == "manual"
    with factory() as session:
        assert count(session, Version) == 1  # the Whisper text was not saved


def test_unexpected_caption_error_keeps_the_video_in_the_retry_cycle(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())

    class Broken:
        def fetch(self, video_id, languages):
            raise ValueError("library changed")

    with pytest.raises(ValueError):  # the job retries soon, visible in Elaborazioni
        acquire_transcript(factory, cfg, video_id, provider=Broken())
    with factory() as session:
        failed = session.get(Video, uuid.UUID(video_id))
        assert failed.acquisition_status == "temporary_error"
        assert failed.transcript_attempts == 1 and failed.next_retry_at is not None
        due = failed.next_retry_at.replace(tzinfo=failed.next_retry_at.tzinfo or UTC)
    # The retry already scheduled keeps its time: the cycle takes the video again then.
    later = due + timedelta(hours=4)
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 1
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 0  # same job, not twice
    with factory.begin() as session:
        assert session.get(Video, uuid.UUID(video_id)).transcript_attempts == 1
        for job in session.scalars(select(Job).where(Job.dedupe_key.like("transcript:%:%:%"))):
            job.state = "failed"  # all its attempts crashed too
    # A retry that ended without a result is counted once and rescheduled.
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 0
    with factory() as session:
        assert session.get(Video, uuid.UUID(video_id)).transcript_attempts == 2


def test_crashed_retry_job_is_counted_and_rescheduled(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    age(factory, video_id, hours=10, due_in=-1)
    assert retry_transcripts(factory, cfg, {})["retry"] == 1
    with factory.begin() as session:
        for job in session.scalars(select(Job).where(Job.dedupe_key.like("transcript:%:%:%"))):
            job.state = "failed"  # e.g. it crashed max_job_attempts times
    assert retry_transcripts(factory, cfg, {})["retry"] == 0
    with factory() as session:
        video = session.get(Video, uuid.UUID(video_id))
        assert video.transcript_attempts == 2
        assert _utc(video.next_retry_at) > datetime.now(UTC) + timedelta(hours=11)


def _utc(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def test_failed_whisper_job_gets_a_new_round_a_day_later(factory, cfg):
    from knowledge_rag.jobs import WHISPER_ROUNDS, retry_transcripts

    config = {
        "whisper": {"enabled": True, "after_attempts": 1},
        "transcript_retry": {"enabled": False},
    }
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    for round_number in range(1, WHISPER_ROUNDS + 1):
        with factory.begin() as session:
            for job in session.scalars(select(Job).where(Job.kind == "whisper")):
                job.state, job.created_at = "failed", datetime.now(UTC) - timedelta(hours=25)
        expected = 1 if round_number < WHISPER_ROUNDS else 0
        assert retry_transcripts(factory, cfg, config)["whisper"] == expected
    with factory() as session:
        whisper_jobs = session.scalars(select(Job).where(Job.kind == "whisper")).all()
        assert len(whisper_jobs) == WHISPER_ROUNDS


def test_manual_retry_asks_youtube_even_during_the_pause(factory, cfg):
    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    acquire_transcript(factory, cfg, second, provider=MustNotCall())  # automatic: postponed
    with factory() as session:
        assert session.get(Video, uuid.UUID(second)).last_error.startswith("Rimandato al ")
    acquire_transcript(factory, cfg, second, provider=WithTranscript(), manual=True)
    with factory() as session:
        assert session.get(Video, uuid.UUID(second)).acquisition_status == "ready"


def test_retry_job_marks_transcript_jobs_as_manual(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_job

    with factory.begin() as session:
        job = enqueue(session, "transcript", {"video_id": "x"}, "transcript:x")
        job.state = "failed"
        job_id = job.id
    with factory.begin() as session:
        retry_job(session, job_id)
    with factory() as session:
        assert session.get(Job, job_id).payload == {"video_id": "x", "manual": True}


@pytest.mark.parametrize(
    ("message", "status"),
    [
        (
            "ERROR: [youtube] x: Private video. Sign in if you've been granted access",
            "whisper_skipped",
        ),
        ("ERROR: [youtube] x: Video unavailable", "whisper_later"),
        ("ERROR: [youtube] x: This video is not available", "whisper_later"),
        ("ERROR: [youtube] x: Video unavailable. This video has been removed", "whisper_skipped"),
        ("ERROR: [youtube] x: Video unavailable. This video is private", "whisper_skipped"),
        (
            "ERROR: [youtube] x: Video unavailable. This video is no longer available because"
            " the YouTube account associated with this video has been terminated.",
            "whisper_skipped",
        ),
        ("ERROR: [youtube] x: Premieres in 5 hours", "whisper_later"),
        ("ERROR: [youtube] x: This live event will begin in 2 days.", "whisper_later"),
        ("ERROR: [youtube] x: Sign in to confirm you're not a bot", "whisper_blocked"),
        (
            "ERROR: [youtube] x: Video unavailable. This content isn't available, try again later",
            "whisper_blocked",
        ),
        ("ERROR: [youtube] x: Unable to download webpage: timed out", "whisper_error"),
        ("ERROR: unable to download video data: HTTP Error 403: Forbidden", "whisper_error"),
    ],
)
def test_whisper_download_errors_permanent_or_temporary(monkeypatch, tmp_path, message, status):
    import sys
    import types

    from knowledge_rag.ingestion.whisper import download_audio

    class DownloadError(Exception):
        pass

    class YoutubeDL:
        def __init__(self, options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download):
            raise DownloadError(message)

    package = types.ModuleType("yt_dlp")
    package.YoutubeDL = YoutubeDL
    utils = types.ModuleType("yt_dlp.utils")
    utils.DownloadError = DownloadError
    monkeypatch.setitem(sys.modules, "yt_dlp", package)
    monkeypatch.setitem(sys.modules, "yt_dlp.utils", utils)
    with pytest.raises(TranscriptUnavailable) as raised:
        download_audio("https://www.youtube.com/watch?v=x", tmp_path, 120)
    assert raised.value.status == status


def test_filtered_reanalysis_keeps_the_previous_analysis(factory, cfg):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("ggggggggggg", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
        # The transcript is shorter than min_chars: filtered, the old analysis stays.
        assert not enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 500}})[
            "enriched"
        ]
    with factory() as session:
        item = session.scalar(select(Item))
        assert item.state == "enriched" and item.last_error is None
        assert count(session, Enrichment) == 1


def test_failed_caption_request_does_not_undo_a_text_that_arrived(factory, cfg):
    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())

    class BlockedWhileWhisperFinishes:
        def fetch(self, external_id, languages):
            acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
            raise TranscriptUnavailable("blocked", "YouTube blocked this IP/request")

    acquire_transcript(factory, cfg, video_id, provider=BlockedWhileWhisperFinishes(), manual=True)
    with factory() as session:
        ready = session.get(Video, uuid.UUID(video_id))
        assert (ready.acquisition_status, ready.transcript_attempts) == ("ready", 1)


def active_track(factory, video_id):
    with factory() as session:
        document = session.scalar(select(Document).where(Document.video_id == uuid.UUID(video_id)))
        return session.get(Version, document.active_version_id).metadata_json.get("track_type")


class HumanCaptions:
    def fetch(self, video_id, languages):
        return {
            "segments": [
                {"text": "Sottotitoli scritti dall'autore.", "start": 0.0, "duration": 4.0}
            ],
            "metadata": {"language": "it", "track_type": "manual", "provider": "fixture"},
        }


def test_manual_retry_fetches_captions_again_for_a_ready_video(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall())  # automatic: nothing
    acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
    assert active_track(factory, video_id) == "manual"


def test_manual_retry_keeps_a_whisper_text_unless_captions_are_human(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
    assert active_track(factory, video_id) == "whisper"  # automatic captions: Whisper stays
    with factory() as session:
        error = session.get(Video, uuid.UUID(video_id)).last_error
        assert error.startswith("Sottotitoli non usati")
    acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
    assert active_track(factory, video_id) == "manual"
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
    assert active_track(factory, video_id) == "manual"  # human captions: never downgraded


def test_manual_retry_never_replaces_an_imported_text(factory, cfg):
    from knowledge_rag.jobs import import_data

    video_id = blocked_video(factory, cfg, {})
    with factory() as session:
        external = session.get(Video, uuid.UUID(video_id)).youtube_video_id
    import_data(
        factory,
        cfg,
        {
            "source_key": f"youtube:{external}",
            "source_type": "youtube_transcript",
            "title": "x",
            "url": "",
            "text": "Testo importato a mano.",
            "metadata": {"provider": "manual", "language": "unknown"},
        },
    )
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall(), manual=True)
    assert active_track(factory, video_id) is None
    with factory() as session:
        assert "importato a mano resta" in session.get(Video, uuid.UUID(video_id)).last_error


def test_abandoned_job_at_its_last_attempt_is_marked_failed(factory, cfg):
    from knowledge_rag.jobs import enqueue

    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
        job_id = job.id
    assert claim_job(factory, cfg, only=("whisper",)) is None
    with factory() as session:
        assert session.get(Job, job_id).state == "failed"


def test_circuit_breaker_leaves_a_video_that_became_ready(factory, cfg, monkeypatch):
    import knowledge_rag.jobs as jobs

    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    age(factory, first, hours=4)
    acquire_transcript(factory, cfg, second, provider=Blocked())
    real_load_config = jobs.load_config

    def whisper_finishes_meanwhile(cfg):
        # Runs between the first read of the video and the circuit breaker.
        with factory.begin() as session:
            session.get(Video, uuid.UUID(first)).acquisition_status = "ready"
        return real_load_config(cfg)

    monkeypatch.setattr(jobs, "load_config", whisper_finishes_meanwhile)
    acquire_transcript(factory, cfg, first, provider=MustNotCall())
    with factory() as session:
        assert session.get(Video, uuid.UUID(first)).acquisition_status == "ready"


def test_blocked_manual_refresh_of_a_ready_video(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
    # Not raised (an immediate job retry would ask YouTube again during the block).
    acquire_transcript(factory, cfg, video_id, provider=Blocked(), manual=True)
    with factory() as session:
        refreshed = session.get(Video, uuid.UUID(video_id))
        assert refreshed.acquisition_status == "ready"
        assert refreshed.last_error.startswith("Sottotitoli non aggiornati")
        assert refreshed.last_blocked_at is not None  # the pause applies to everyone


def test_pause_lasts_when_the_blocked_video_gets_its_text(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    age(factory, first, hours=10, due_in=-1)
    acquire_transcript(factory, cfg, second, provider=Blocked())
    # Whisper transcribes the video blocked last, a few minutes later.
    acquire_transcript(factory, cfg, second, provider=FakeWhisper(), source="whisper")
    assert retry_transcripts(factory, cfg, {})["retry"] == 0  # still inside the pause
    later = datetime.now(UTC) + timedelta(hours=3, minutes=1)
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 1


def test_without_caption_retries_whisper_starts_after_the_first_block(factory, cfg):
    config = {"whisper": {"enabled": True}, "transcript_retry": {"enabled": False}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory() as session:
        assert session.get(Video, uuid.UUID(video_id)).next_retry_at is None
        assert len(session.scalars(select(Job).where(Job.kind == "whisper")).all()) == 1


def test_whisper_backlog_is_queued_a_batch_per_round(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    first, second = two_videos(factory, cfg)
    with factory.begin() as session:
        for video_id in (first, second):
            session.get(Video, uuid.UUID(video_id)).acquisition_status = "no_transcript"
    config = {"whisper": {"enabled": True, "batch": 1}}
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1
    # At most `batch` jobs wait at a time: the next one after the first has run.
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.kind == "whisper")).state = "done"
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0


def test_retry_with_unexpected_error_keeps_the_whisper_fallback():
    from types import SimpleNamespace

    from knowledge_rag.jobs import wants_whisper

    config = {"whisper": {"enabled": True, "after_attempts": 2}}
    blocked_at = datetime.now(UTC)  # a blocked video whose retry hit an unexpected error
    retried = SimpleNamespace(
        acquisition_status="temporary_error", transcript_attempts=2, last_blocked_at=blocked_at
    )
    new = SimpleNamespace(
        acquisition_status="temporary_error", transcript_attempts=0, last_blocked_at=blocked_at
    )
    assert wants_whisper(retried, config) and not wants_whisper(new, config)


def test_blocked_audio_download_pauses_the_transcriber(factory, cfg, monkeypatch):
    import knowledge_rag.jobs as jobs

    config = {"whisper": {"enabled": True}}
    first, second = two_videos(factory, cfg, config)
    # A caption block does not pause Whisper: audio downloads work then.
    acquire_transcript(factory, cfg, first, provider=Blocked())
    assert jobs.whisper_paused_until(factory, cfg) is None
    with factory.begin() as session:
        for video_id in (first, second):
            jobs.enqueue(session, "whisper", {"video_id": video_id}, f"whisper:{video_id}")
    blocked = FakeWhisper(("whisper_blocked", "Sign in to confirm you're not a bot"))
    real = jobs.acquire_transcript
    monkeypatch.setattr(
        jobs, "acquire_transcript", lambda f, c, v, **k: real(f, c, v, provider=blocked, **k)
    )
    jobs.run_claimed(factory, cfg, claim_job(factory, cfg, only=("whisper",)))
    assert len(blocked.calls) == 1
    assert jobs.whisper_paused_until(factory, cfg) is not None
    # During the pause the transcriber takes no job: no attempt used, YouTube not asked.
    jobs.transcriber(factory, cfg, once=True)
    assert len(blocked.calls) == 1
    with factory() as session:
        untouched = session.scalar(select(Job).where(Job.state == "pending", Job.kind == "whisper"))
        assert untouched.attempts == 0


def test_manual_refresh_with_a_new_text_is_analysed_again(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
    with factory.begin() as session:
        session.scalar(select(Item)).state = "enriched"
    acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
    with factory.begin() as session:
        item = session.scalar(select(Item))
        assert item.state == "new"
        item.state = "enriched"
    # The same text again: nothing to analyse.
    acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
    with factory() as session:
        assert session.scalar(select(Item)).state == "enriched"


def test_whisper_without_retries_waits_for_a_first_error_job(factory, cfg):
    from types import SimpleNamespace

    from knowledge_rag.jobs import wants_whisper

    config = {"whisper": {"enabled": True}, "transcript_retry": {"enabled": False}}
    at = datetime.now(UTC)
    blocked = SimpleNamespace(
        acquisition_status="blocked", transcript_attempts=1, last_blocked_at=at
    )
    first_error = SimpleNamespace(
        acquisition_status="temporary_error", transcript_attempts=0, last_blocked_at=None
    )
    assert wants_whisper(blocked, config) and not wants_whisper(first_error, config)
    # Blocked, then its Ritenta crashed: attempts no longer grow, Whisper is still wanted.
    crashed = SimpleNamespace(
        acquisition_status="temporary_error", transcript_attempts=1, last_blocked_at=at
    )
    assert wants_whisper(crashed, config)


def test_retry_round_reports_the_pause(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    paused_until = retry_transcripts(factory, cfg, {})["paused_until"]
    assert paused_until is not None and paused_until > datetime.now(UTC) + timedelta(hours=2)


def test_whisper_retry_rounds_respect_the_waiting_cap(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_transcripts

    first, second = two_videos(factory, cfg)
    with factory.begin() as session:
        for video_id in (first, second):
            session.get(Video, uuid.UUID(video_id)).acquisition_status = "no_transcript"
        # `first` already failed a day ago; `second` waits for the transcriber.
        failed = enqueue(session, "whisper", {"video_id": first}, f"whisper:{first}")
        failed.state, failed.created_at = "failed", datetime.now(UTC) - timedelta(hours=25)
        enqueue(session, "whisper", {"video_id": second}, f"whisper:{second}")
    config = {"whisper": {"enabled": True, "batch": 1}}
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0  # cap full
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.dedupe_key == f"whisper:{second}")).state = "done"
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1  # the retry round of first


def test_postponed_video_is_asked_once_when_retries_are_turned_off(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    acquire_transcript(factory, cfg, second, provider=MustNotCall())  # postponed, 0 attempts
    age(factory, first, hours=10)
    with factory.begin() as session:
        session.get(Video, uuid.UUID(second)).next_retry_at = datetime.now(UTC)
    config = {"transcript_retry": {"enabled": False}}
    assert retry_transcripts(factory, cfg, config)["retry"] == 1
    assert retry_transcripts(factory, cfg, config)["retry"] == 0


def test_no_second_caption_request_while_one_is_waiting(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    age(factory, video_id, hours=10, due_in=-1)
    with factory.begin() as session:
        # e.g. the user pressed Ritenta on the original job of the video.
        session.scalar(
            select(Job).where(Job.dedupe_key == f"transcript:{video_id}")
        ).state = "pending"
    assert retry_transcripts(factory, cfg, {})["retry"] == 0
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.dedupe_key == f"transcript:{video_id}")).state = "done"
    assert retry_transcripts(factory, cfg, {})["retry"] == 1


def test_whisper_round_waits_a_day_from_the_last_failure(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_transcripts

    config = {"whisper": {"enabled": True}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        session.get(Video, uuid.UUID(video_id)).acquisition_status = "no_transcript"
        old = enqueue(session, "whisper", {"video_id": video_id}, f"whisper:{video_id}")
        # Created two days ago, but its last attempt failed one hour ago.
        old.state, old.created_at = "failed", datetime.now(UTC) - timedelta(days=2)
        session.flush()
        session.add(
            JobStep(
                job_id=old.id,
                attempt=5,
                state="failed",
                created_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0
    later = datetime.now(UTC) + timedelta(hours=24)
    assert retry_transcripts(factory, cfg, config, later)["whisper"] == 1


def test_ritenta_lasts_through_the_quick_retries_of_its_job(factory, cfg):
    from knowledge_rag.jobs import enqueue, finish_job, retry_job

    with factory.begin() as session:
        job = enqueue(session, "transcript", {"video_id": "x"}, "transcript:x")
        job.state = "failed"
        job_id = job.id
    with factory.begin() as session:
        retry_job(session, job_id)
    finish_job(factory, cfg, claim_job(factory, cfg), error=RuntimeError("rete"))
    with factory.begin() as session:
        retried = session.get(Job, job_id)
        assert retried.state == "retry" and retried.payload["manual"] is True
        retried.next_attempt_at = datetime.now(UTC)
    finish_job(factory, cfg, claim_job(factory, cfg))
    with factory() as session:
        assert session.get(Job, job_id).payload == {"video_id": "x"}  # ended: flag gone


def test_abandoned_first_caption_job_puts_the_video_back_in_the_retries(factory, cfg):
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("hhhhhhhhhhh", RECENT)]))
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.kind == "transcript"))
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
    claim_job(factory, cfg)
    with factory() as session:
        stuck = session.scalar(select(Video))
        assert stuck.acquisition_status == "temporary_error"
        assert stuck.next_retry_at is not None


def test_manual_import_takes_the_global_lock_before_touching_the_video(factory, cfg, monkeypatch):
    import knowledge_rag.jobs as jobs

    video_id = blocked_video(factory, cfg, {})
    with factory() as session:
        external = session.get(Video, uuid.UUID(video_id)).youtube_video_id
    order = []

    def recording_lock(session, key):
        order.append(any(isinstance(row, Video) for row in session.dirty))

    monkeypatch.setattr(jobs, "source_lock", recording_lock)
    jobs.import_data(
        factory,
        cfg,
        {
            "source_key": f"youtube:{external}",
            "source_type": "youtube_transcript",
            "title": "x",
            "url": "",
            "text": "Testo importato a mano.",
            "segments": [{"text": "Testo importato a mano.", "start": 0.0, "duration": 1.0}],
            "metadata": {"provider": "manual", "language": "unknown"},
        },
    )
    assert order and order[0] is False  # locked while the video row was still untouched
    with factory() as session:
        assert session.get(Video, uuid.UUID(video_id)).acquisition_status == "ready"


def test_abandoned_job_without_caption_retries_is_still_requested_again(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"transcript_retry": {"enabled": False}}
    write_config(cfg, {"channels": [{"reference": "UCtest"}], **config})
    sync_channels(factory, cfg, FakeMetadata([video("iiiiiiiiiii", RECENT)]))
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.kind == "transcript"))
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
    claim_job(factory, cfg)
    with factory() as session:
        stuck = session.scalar(select(Video))
        assert stuck.acquisition_status == "temporary_error"
        assert stuck.next_retry_at is not None
    later = datetime.now(UTC) + timedelta(seconds=1)
    assert retry_transcripts(factory, cfg, config, later)["retry"] == 1


def test_whisper_does_not_wait_for_more_attempts_than_max_attempts():
    from types import SimpleNamespace

    from knowledge_rag.jobs import wants_whisper

    config = {
        "whisper": {"enabled": True, "after_attempts": 5},
        "transcript_retry": {"max_attempts": 2},
    }
    blocked = SimpleNamespace(
        acquisition_status="blocked", transcript_attempts=2, last_blocked_at=datetime.now(UTC)
    )
    assert wants_whisper(blocked, config)
    blocked.transcript_attempts = 1
    assert not wants_whisper(blocked, config)


def test_whisper_only_for_videos_youtube_actually_blocked():
    from types import SimpleNamespace

    from knowledge_rag.jobs import wants_whisper

    config = {"whisper": {"enabled": True}, "transcript_retry": {"enabled": False}}
    # Postponed by the circuit breaker before any request, or only unexpected errors.
    postponed = SimpleNamespace(acquisition_status="blocked", transcript_attempts=0)
    postponed.last_blocked_at = None
    errors = SimpleNamespace(acquisition_status="temporary_error", transcript_attempts=3)
    errors.last_blocked_at = None
    assert not wants_whisper(postponed, config)
    assert not wants_whisper(errors, {"whisper": {"enabled": True}})


@pytest.mark.parametrize(
    ("section", "value", "enabled"),
    [("transcript_retry", False, False), ("transcript_retry", True, True), ("whisper", True, True)],
)
def test_config_sections_accept_true_or_false(section, value, enabled):
    from knowledge_rag.jobs import retry_settings, whisper_settings

    read = retry_settings if section == "transcript_retry" else whisper_settings
    spec = read({section: value})
    assert spec["enabled"] is enabled and "batch" in spec
    defaults = read({})
    assert read({section: 3}) == read({section: "si"}) == defaults  # wrong value: defaults


def test_withdrawn_video_is_not_brought_back_by_automatic_retries(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts
    from knowledge_rag.storage import withdraw_document

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, {})  # Whisper on only for the retry round below
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory.begin() as session:
        document = session.scalar(select(Document).where(Document.video_id == uuid.UUID(video_id)))
        withdraw_document(session, document.id, cfg)
        stuck = session.get(Video, uuid.UUID(video_id))
        stuck.next_retry_at = stuck.last_blocked_at = datetime.now(UTC) - timedelta(days=1)
    queued = retry_transcripts(factory, cfg, config)
    assert (queued["retry"], queued["whisper"]) == (0, 0)
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall())  # automatic: nothing
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
    with factory() as session:
        assert session.scalar(select(Document)).enabled is True  # Ritenta: the user's choice


def test_sweep_leaves_a_ready_video_and_survives_a_broken_config(factory, cfg):
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("jjjjjjjjjjj", RECENT)]))
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.kind == "transcript"))
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
        session.scalar(select(Video)).acquisition_status = "temporary_error"
    cfg.config_file.write_text("transcript_retry: [rotto", encoding="utf-8")
    claim_job(factory, cfg)  # no exception: the worker loop goes on
    with factory() as session:
        assert session.scalar(select(Job).where(Job.kind == "transcript")).state == "failed"
        assert session.scalar(select(Video)).next_retry_at is not None
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.kind == "transcript"))
        job.state = "running"
        session.scalar(select(Video)).acquisition_status = "ready"
    claim_job(factory, cfg)
    with factory() as session:
        assert session.scalar(select(Video)).acquisition_status == "ready"


def _fake_yt_dlp(monkeypatch, info, returned=True):
    import sys
    import types

    class YoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download):
            assert self.options["match_filter"](info) is not None  # filtered: no file
            return info if returned else None

    package = types.ModuleType("yt_dlp")
    package.YoutubeDL = YoutubeDL
    utils = types.ModuleType("yt_dlp.utils")
    utils.DownloadError = type("DownloadError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "yt_dlp", package)
    monkeypatch.setitem(sys.modules, "yt_dlp.utils", utils)


@pytest.mark.parametrize("returned", [True, False])  # yt-dlp may return no info when filtered
@pytest.mark.parametrize(
    ("info", "status"),
    [
        ({"is_live": True, "duration": None}, "whisper_later"),
        ({"live_status": "is_upcoming"}, "whisper_later"),
        ({"duration": 3 * 3600}, "whisper_skipped"),
    ],
)
def test_live_video_is_retried_later_and_long_video_skipped(
    monkeypatch, tmp_path, info, status, returned
):
    from knowledge_rag.ingestion.whisper import download_audio

    _fake_yt_dlp(monkeypatch, info, returned)
    with pytest.raises(TranscriptUnavailable) as raised:
        download_audio("https://www.youtube.com/watch?v=x", tmp_path, 120)
    assert raised.value.status == status


def test_changed_whisper_model_replaces_the_loaded_one(monkeypatch):
    import sys
    import types

    import knowledge_rag.ingestion.whisper as whisper

    module = types.ModuleType("faster_whisper")
    module.WhisperModel = lambda name, device, compute_type: name
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    monkeypatch.setattr(whisper, "_MODELS", {})
    assert whisper.load_model("small", "cpu", "int8") == "small"
    assert whisper.load_model("small", "cpu", "int8") == "small"
    assert whisper.load_model("medium", "cpu", "int8") == "medium"
    assert list(whisper._MODELS) == [("medium", "cpu", "int8")]


def test_transcripts_command_shows_next_retry_in_rome_time(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    import knowledge_rag.cli as cli

    video_id = blocked_video(factory, cfg, {})
    with factory.begin() as session:
        stuck = session.get(Video, uuid.UUID(video_id))
        stuck.acquisition_status = "blocked"
        stuck.next_retry_at = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    result = CliRunner().invoke(cli.app, ["transcripts"])
    assert result.exit_code == 0, result.output
    assert "prossimo riprovo: 10/12 11:00" in result.output
    with factory.begin() as session:
        stuck = session.get(Video, uuid.UUID(video_id))
        stuck.last_blocked_at = datetime(2026, 12, 10, 9, 30, tzinfo=UTC)  # pause until 12:30
    result = CliRunner().invoke(cli.app, ["transcripts"])
    assert "prossimo riprovo: 10/12 13:30" in result.output  # Rome time, after the pause


def test_retries_off_do_not_ask_twice_for_a_video_with_a_waiting_job(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"transcript_retry": {"enabled": False}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        postponed = session.get(Video, uuid.UUID(video_id))
        postponed.acquisition_status, postponed.transcript_attempts = "blocked", 0
        postponed.next_retry_at = datetime.now(UTC) - timedelta(minutes=1)
        session.scalar(select(Job).where(Job.kind == "transcript")).state = "pending"  # Ritenta
    assert retry_transcripts(factory, cfg, config)["retry"] == 0


def test_interrupted_job_says_so_instead_of_an_older_error(factory, cfg):
    from knowledge_rag.jobs import enqueue

    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.last_error = "RuntimeError: Whisper: YouTube blocca i download audio"
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
        job_id = job.id
    claim_job(factory, cfg, only=("whisper",))
    with factory() as session:
        assert session.get(Job, job_id).last_error == "Interrotto senza risultato"


def test_caption_job_failing_before_any_answer_puts_the_video_back(factory, cfg, monkeypatch):
    import knowledge_rag.jobs as jobs

    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("kkkkkkkkkkk", RECENT)]))

    def broken(cfg):
        raise ValueError("config.yaml illeggibile")

    monkeypatch.setattr(jobs, "load_config", broken)
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.kind == "transcript")).attempts = (
            cfg.max_job_attempts - 1
        )
    claimed = claim_job(factory, cfg)
    with pytest.raises(ValueError) as raised:
        jobs.execute_job(factory, cfg, claimed)
    jobs.finish_job(factory, cfg, claimed, raised.value)
    with factory() as session:
        stuck = session.scalar(select(Video))
        assert stuck.acquisition_status == "temporary_error"  # no longer "pending" for good
        assert stuck.next_retry_at is not None


def test_transcripts_command_without_retries_shows_only_first_requests(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    import knowledge_rag.cli as cli

    video_id = blocked_video(factory, cfg, {"transcript_retry": {"enabled": False}})
    with factory.begin() as session:
        asked = session.get(Video, uuid.UUID(video_id))
        asked.acquisition_status, asked.transcript_attempts = "blocked", 2
        asked.next_retry_at = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)  # left from before
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    result = CliRunner().invoke(cli.app, ["transcripts"])
    assert "prossimo riprovo: nessuno" in result.output


def test_broken_config_does_not_stop_the_whisper_pause_check(factory, cfg):
    from knowledge_rag.jobs import whisper_paused_until

    cfg.config_file.write_text("whisper: [rotto", encoding="utf-8")
    assert whisper_paused_until(factory, cfg) is None


def test_interrupted_ritenta_job_loses_its_manual_flag(factory, cfg):
    from knowledge_rag.jobs import enqueue

    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x", "manual": True}, "whisper:x")
        job.state, job.attempts = "running", cfg.max_job_attempts
        job.lease_until = datetime.now(UTC) - timedelta(minutes=1)
        job_id = job.id
    claim_job(factory, cfg, only=("whisper",))
    with factory() as session:
        assert session.get(Job, job_id).payload == {"video_id": "x"}


def test_transcripts_command_skips_withdrawn_and_busy_videos(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    import knowledge_rag.cli as cli
    from knowledge_rag.storage import withdraw_document

    video_id = blocked_video(factory, cfg, {})
    with factory.begin() as session:
        stuck = session.get(Video, uuid.UUID(video_id))
        stuck.acquisition_status = "blocked"
        stuck.next_retry_at = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
        session.scalar(select(Job).where(Job.kind == "transcript")).state = "pending"
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    assert "prossimo riprovo: nessuno" in CliRunner().invoke(cli.app, ["transcripts"]).output
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.kind == "transcript")).state = "done"
        withdraw_document(session, session.scalar(select(Document)).id, cfg)
    assert "prossimo riprovo: nessuno" in CliRunner().invoke(cli.app, ["transcripts"]).output


def test_malformed_transcript_job_does_not_stop_the_loops(factory, cfg):
    from knowledge_rag.jobs import enqueue, finish_job

    with factory.begin() as session:
        job = enqueue(session, "transcript", {"video_id": "x"}, "transcript:x")
        job.attempts = cfg.max_job_attempts - 1
    claimed = claim_job(factory, cfg)
    finish_job(factory, cfg, claimed, RuntimeError("payload sbagliato"))  # no exception
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.dedupe_key == "transcript:x"))
        assert job.state == "failed"
        job.state, job.lease_until = "running", datetime.now(UTC) - timedelta(minutes=1)
    assert claim_job(factory, cfg) is None  # the sweep handles it too


@pytest.mark.parametrize(("captions", "track"), [("auto", "whisper"), ("human", "manual")])
def test_ritenta_compares_with_a_text_that_arrived_during_the_fetch(factory, cfg, captions, track):
    video_id = blocked_video(factory, cfg, {})
    provider = WithTranscript() if captions == "auto" else HumanCaptions()

    class WhisperFinishesFirst:
        def fetch(self, external_id, languages):
            acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
            return provider.fetch(external_id, languages)

    acquire_transcript(factory, cfg, video_id, provider=WhisperFinishesFirst(), manual=True)
    # Automatic captions are not better than Whisper; human ones are.
    assert active_track(factory, video_id) == track


def test_circuit_breaker_keeps_the_error_of_a_video_that_was_not_blocked(factory, cfg):
    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    with factory.begin() as session:
        crashed = session.get(Video, uuid.UUID(second))
        crashed.acquisition_status, crashed.last_error = "temporary_error", "ConnectError: rete"
    acquire_transcript(factory, cfg, second, provider=MustNotCall())  # postponed
    with factory() as session:
        crashed = session.get(Video, uuid.UUID(second))
        assert (crashed.acquisition_status, crashed.last_error) == (
            "temporary_error",
            "ConnectError: rete",
        )
        assert crashed.next_retry_at is not None


def test_first_new_retry_of_a_round_is_not_delayed(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_transcripts

    first, second = two_videos(factory, cfg)
    past = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        for position, video_id in enumerate((first, second)):
            due = session.get(Video, uuid.UUID(video_id))
            due.acquisition_status, due.transcript_attempts = "blocked", 1
            due.last_blocked_at = past
            due.next_retry_at = past + timedelta(minutes=position)
        crashed = session.get(Video, uuid.UUID(first))  # its retry job already ended
        due_at = int(crashed.next_retry_at.timestamp())
        enqueue(session, "transcript", {"video_id": first}, f"transcript:{first}:1:{due_at}")
        session.scalar(
            select(Job).where(Job.dedupe_key == f"transcript:{first}:1:{due_at}")
        ).state = "failed"
    started = datetime.now(UTC)
    assert retry_transcripts(factory, cfg, {}, started)["retry"] == 1
    with factory() as session:
        created = session.scalar(
            select(Job).where(Job.dedupe_key.startswith(f"transcript:{second}:"))
        )
        assert created.next_attempt_at.replace(tzinfo=UTC) == started.replace(tzinfo=UTC)


def test_imported_text_replacing_another_is_analysed_again(factory, cfg):
    from knowledge_rag.jobs import import_data

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
    with factory.begin() as session:
        session.scalar(select(Item)).state = "enriched"
        external = session.get(Video, uuid.UUID(video_id)).youtube_video_id
    import_data(
        factory,
        cfg,
        {
            "source_key": f"youtube:{external}",
            "source_type": "youtube_transcript",
            "title": "x",
            "url": "",
            "text": "Trascrizione corretta a mano.",
            "metadata": {"provider": "manual", "language": "unknown"},
        },
    )
    with factory() as session:
        assert session.scalar(select(Item)).state == "new"


def test_wrong_values_inside_a_config_section_keep_their_defaults():
    from knowledge_rag.jobs import (
        RETRY_DEFAULTS,
        WHISPER_DEFAULTS,
        retry_settings,
        whisper_settings,
    )

    spec = whisper_settings(
        {"whisper": {"enabled": True, "statuses": "blocked", "batch": None, "model": 3}}
    )
    assert spec["enabled"] is True and spec["statuses"] == ["blocked"]
    assert (spec["batch"], spec["model"]) == (WHISPER_DEFAULTS["batch"], WHISPER_DEFAULTS["model"])
    retries = retry_settings(
        {"transcript_retry": {"cooldown_hours": 1.5, "batch": 2.5, "enabled": "no"}}
    )
    assert retries["cooldown_hours"] == 1.5
    assert retries["batch"] == RETRY_DEFAULTS["batch"]
    assert retries["enabled"] is RETRY_DEFAULTS["enabled"]


def test_whisper_round_reads_nothing_more_when_the_queue_is_full(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_transcripts

    config = {"whisper": {"enabled": True, "after_attempts": 1, "batch": 1}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        enqueue(session, "whisper", {"video_id": "other"}, "whisper:other")  # cap reached
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = datetime.now(UTC) - timedelta(days=1)
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0
    with factory.begin() as session:
        session.scalar(select(Job).where(Job.dedupe_key == "whisper:other")).state = "done"
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1


def test_transcriber_runs_nothing_while_whisper_is_turned_off(factory, cfg):
    from knowledge_rag.jobs import enqueue, transcriber

    write_config(cfg, {"whisper": {"enabled": False}})
    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job_id = job.id
    transcriber(factory, cfg, once=True)
    with factory() as session:
        assert session.get(Job, job_id).state == "pending"


def test_whisper_jobs_waiting_with_no_transcriber_are_reported(factory, cfg):
    from knowledge_rag.jobs import enqueue, whisper_stalled

    write_config(cfg, {"whisper": {"enabled": True}})
    with factory.begin() as session:
        enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
    assert not whisper_stalled(factory, cfg)  # just queued
    later = datetime.now(UTC) + timedelta(hours=2)
    assert whisper_stalled(factory, cfg, later)


def test_retries_off_first_request_that_ended_is_not_shown_as_due(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"transcript_retry": {"enabled": False}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        stuck = session.get(Video, uuid.UUID(video_id))
        stuck.acquisition_status, stuck.transcript_attempts = "temporary_error", 0
        stuck.next_retry_at = datetime.now(UTC) - timedelta(minutes=1)
    assert retry_transcripts(factory, cfg, config)["retry"] == 1
    with factory.begin() as session:
        for job in session.scalars(select(Job).where(Job.kind == "transcript")):
            job.state = "failed"
    retry_transcripts(factory, cfg, config)
    with factory() as session:
        assert session.get(Video, uuid.UUID(video_id)).next_retry_at is None


def test_ritenta_refused_while_another_job_asks_for_the_same_video(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_job

    with factory.begin() as session:
        old = enqueue(session, "transcript", {"video_id": "v"}, "transcript:v")
        old.state = "done"
        enqueue(session, "transcript", {"video_id": "v"}, "transcript:v:2:1")  # waiting
        old_id = old.id
    with factory.begin() as session, pytest.raises(ValueError):
        retry_job(session, old_id)


def test_fractional_minutes_are_accepted():
    from knowledge_rag.jobs import whisper_settings

    assert whisper_settings({"whisper": {"max_minutes": 45.5}})["max_minutes"] == 45.5


def test_whisper_job_for_a_withdrawn_video_fails_so_it_can_come_back(factory, cfg):
    from knowledge_rag.jobs import enqueue, run_claimed
    from knowledge_rag.storage import withdraw_document

    video_id = blocked_video(factory, cfg, {"whisper": {"enabled": True}})
    with factory.begin() as session:
        withdraw_document(session, session.scalar(select(Document)).id, cfg)
        job = enqueue(session, "whisper", {"video_id": video_id}, f"whisper:{video_id}")
        job_id = job.id
    run_claimed(factory, cfg, claim_job(factory, cfg, only=("whisper",)))
    with factory() as session:
        ended = session.get(Job, job_id)
        assert (ended.state, ended.attempts) == ("failed", 1)  # at once, not "done"
        assert "ritirato" in ended.last_error


def test_long_running_whisper_job_is_not_reported_as_stalled(factory, cfg):
    from knowledge_rag.jobs import enqueue, whisper_stalled

    later = datetime.now(UTC) + timedelta(hours=2)
    with factory.begin() as session:
        enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        running = enqueue(session, "whisper", {"video_id": "y"}, "whisper:y")
        running.state, running.lease_until = "running", later + timedelta(minutes=5)
    assert not whisper_stalled(factory, cfg, later)


def test_config_mistake_is_logged_once(capsys):
    from knowledge_rag.jobs import whisper_settings

    for _ in range(3):
        whisper_settings({"whisper": {"batch": "trenta"}})
    assert capsys.readouterr().out.count("whisper.batch non valido") == 1


@pytest.mark.parametrize(("captions", "track"), [("auto", "whisper"), ("human", "manual")])
def test_queued_whisper_job_replaces_only_automatic_captions(factory, cfg, captions, track):
    video_id = blocked_video(factory, cfg, {})
    provider = WithTranscript() if captions == "auto" else HumanCaptions()
    acquire_transcript(factory, cfg, video_id, provider=provider)  # a caption retry succeeds
    acquire_transcript(factory, cfg, video_id, provider=FakeWhisper(), source="whisper")
    assert active_track(factory, video_id) == track


def test_end_of_a_whisper_pause_is_not_reported_as_stalled(factory, cfg):
    from knowledge_rag.jobs import WHISPER_BLOCKED, enqueue, whisper_stalled

    write_config(cfg, {"whisper": {"enabled": True}})
    blocked_at = datetime.now(UTC)
    with factory.begin() as session:
        enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        failed = enqueue(session, "whisper", {"video_id": "y"}, "whisper:y")
        failed.state = "retry"
        session.add(JobStep(job_id=failed.id, attempt=1, state="retry", detail=WHISPER_BLOCKED))
    just_after = blocked_at + timedelta(hours=3, minutes=1)  # pause of 3 hours just ended
    assert not whisper_stalled(factory, cfg, just_after)
    assert whisper_stalled(factory, cfg, blocked_at + timedelta(hours=5))


def test_whisper_broken_for_everyone_sends_one_trial_job_that_uses_no_round(factory, cfg):
    from knowledge_rag.jobs import WHISPER_ROUNDS, enqueue, retry_transcripts, whisper_failing

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    long_ago = datetime.now(UTC) - timedelta(days=3)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = long_ago
        for n in range(5):  # e.g. the GPU is not visible: every job fails
            job = enqueue(session, "whisper", {"video_id": f"other{n}"}, f"whisper:other{n}")
            job.state = "failed"
            session.add(JobStep(job_id=job.id, attempt=5, state="failed", created_at=long_ago))
    with factory() as session:
        assert whisper_failing(session)
    for _ in range(WHISPER_ROUNDS + 1):
        assert retry_transcripts(factory, cfg, config)["whisper"] == 1  # one trial at a time
        assert retry_transcripts(factory, cfg, config)["whisper"] == 0
        with factory.begin() as session:
            trial = session.scalar(select(Job).where(Job.state == "pending"))
            assert trial.payload == {"video_id": video_id, "probe": True}
            trial.state = "failed"
            session.add(JobStep(job_id=trial.id, attempt=5, state="failed", created_at=long_ago))
    # Still a trial after more failures than WHISPER_ROUNDS: they used no round of the video.


def test_unknown_config_key_is_reported_and_ignored(capsys):
    from knowledge_rag.jobs import whisper_settings

    assert "modle" not in whisper_settings({"whisper": {"modle": "small"}})
    assert "whisper.modle non è un'impostazione nota" in capsys.readouterr().out


def test_whisper_text_dropped_for_a_better_one_says_so(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())  # automatic captions

    class HumanCaptionsArriveDuringWhisper(FakeWhisper):
        def fetch(self, video_url, languages=None):
            acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
            return super().fetch(video_url, languages)

    acquire_transcript(
        factory, cfg, video_id, provider=HumanCaptionsArriveDuringWhisper(), source="whisper"
    )
    assert active_track(factory, video_id) == "manual"
    with factory() as session:
        error = session.get(Video, uuid.UUID(video_id)).last_error
        assert error.startswith("Trascrizione Whisper non usata")


class WhisperBlockedDownload:
    def fetch(self, video_url, languages=None):
        raise TranscriptUnavailable("whisper_blocked", "Sign in to confirm you're not a bot")


def test_blocked_audio_download_pauses_whisper_even_for_a_ready_video(factory, cfg):
    from knowledge_rag.jobs import WHISPER_BLOCKED

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())  # automatic captions
    with pytest.raises(RuntimeError, match=WHISPER_BLOCKED):
        acquire_transcript(
            factory, cfg, video_id, provider=WhisperBlockedDownload(), source="whisper"
        )
    assert active_track(factory, video_id) == "auto"


def _failed_whisper_jobs(session, error=None, count=5):
    from knowledge_rag.jobs import enqueue

    for n in range(count):
        job = enqueue(session, "whisper", {"video_id": f"f{n}"}, f"whisper:f{n}")
        job.state, job.last_error = "failed", error
        session.add(JobStep(job_id=job.id, attempt=5, state="failed", detail=error))


def test_no_full_whisper_job_for_a_new_block_while_whisper_is_failing(factory, cfg):
    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        _failed_whisper_jobs(session)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory() as session:
        assert session.scalar(select(Job).where(Job.dedupe_key == f"whisper:{video_id}")) is None


def test_youtube_blocks_do_not_mean_that_whisper_is_broken(factory, cfg):
    from knowledge_rag.jobs import WHISPER_BLOCKED, whisper_failing

    with factory.begin() as session:
        _failed_whisper_jobs(session, f"RuntimeError: Whisper: {WHISPER_BLOCKED}: bot")
    with factory() as session:
        assert not whisper_failing(session)


def test_same_text_filtered_on_reanalysis_is_filtered(factory, cfg):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("lllllllllll", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        with factory.begin() as session:
            session.scalar(select(Item)).state = "new"  # e.g. reset after new interests
        enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 500}})
    with factory() as session:
        assert session.scalar(select(Item)).state == "filtered"


def test_live_video_is_checked_again_without_using_a_whisper_round(factory, cfg):
    from knowledge_rag.jobs import (
        WHISPER_LATER,
        JobSkipped,
        retry_transcripts,
        whisper_failing,
    )

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    acquire_transcript(factory, cfg, video_id, provider=Blocked())  # queues whisper:{id}
    live = FakeWhisper(("whisper_later", "video in diretta: audio non ancora finale"))
    with pytest.raises(JobSkipped, match=WHISPER_LATER) as raised:
        acquire_transcript(factory, cfg, video_id, provider=live, source="whisper")
    long_ago = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        job = session.scalar(select(Job).where(Job.dedupe_key == f"whisper:{video_id}"))
        job.state, job.last_error = "failed", f"JobSkipped: {raised.value}"
        session.add(JobStep(job_id=job.id, attempt=1, state="failed", created_at=long_ago))
    with factory() as session:
        assert not whisper_failing(session)
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1
    with factory() as session:
        again = session.scalar(select(Job).where(Job.state == "pending", Job.kind == "whisper"))
        assert again.dedupe_key == f"whisper:{video_id}:1"
    with factory() as session:  # a "later" check is not one of its rounds
        whisper_jobs = select(func.count()).select_from(Job).where(Job.kind == "whisper")
        assert session.scalar(whisper_jobs) == 2


def test_withdrawn_caption_retry_counts_no_attempt(factory, cfg):
    from knowledge_rag.storage import withdraw_document

    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    with factory.begin() as session:
        withdraw_document(session, session.scalar(select(Document)).id, cfg)
        before = session.get(Video, uuid.UUID(video_id)).next_retry_at
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall())
    with factory() as session:
        video_row = session.get(Video, uuid.UUID(video_id))
        assert video_row.transcript_attempts == 1
        assert _utc(video_row.next_retry_at) < _utc(before)  # new due time: a new job key


def test_whisper_turned_off_is_not_a_stall(factory, cfg):
    from knowledge_rag.jobs import enqueue, whisper_stalled

    write_config(cfg, {"whisper": {"enabled": False}})
    with factory.begin() as session:
        enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
    assert not whisper_stalled(factory, cfg, datetime.now(UTC) + timedelta(hours=2))


def test_whisper_job_that_did_not_run_says_nothing_about_whisper(factory, cfg):
    from knowledge_rag.jobs import NOT_RUN, enqueue, run_claimed, whisper_failing

    video_id = blocked_video(factory, cfg, {"whisper": {"enabled": True}})
    acquire_transcript(factory, cfg, video_id, provider=HumanCaptions())  # ready, not auto
    with factory.begin() as session:
        _failed_whisper_jobs(session)
        enqueue(session, "whisper", {"video_id": video_id}, f"whisper:{video_id}")
    run_claimed(factory, cfg, claim_job(factory, cfg, only=("whisper",)))
    with factory() as session:
        done = session.scalar(select(Job).where(Job.dedupe_key == f"whisper:{video_id}"))
        assert done.state == "done"
        final = select(JobStep.detail).where(JobStep.job_id == done.id, JobStep.state == "done")
        assert session.scalar(final) == NOT_RUN
        assert whisper_failing(session)  # still broken: that job never ran Whisper


def test_whisper_skipped_for_a_withdrawn_document_uses_no_round(factory, cfg):
    from knowledge_rag.jobs import WITHDRAWN_SKIPPED, enqueue, retry_transcripts

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    long_ago = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = long_ago
        for n in range(3):  # withdrawn and restored three times
            key = f"whisper:{video_id}:{n}" if n else f"whisper:{video_id}"
            job = enqueue(session, "whisper", {"video_id": video_id}, key)
            job.state, job.last_error = "failed", f"JobSkipped: {WITHDRAWN_SKIPPED}"
            session.add(JobStep(job_id=job.id, attempt=1, state="failed", created_at=long_ago))
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1  # still has its rounds


def test_new_video_withdrawn_before_its_first_request_gets_it_after_restore(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts
    from knowledge_rag.storage import withdraw_document

    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("mmmmmmmmmmm", RECENT)]))
    with factory.begin() as session:
        withdraw_document(session, session.scalar(select(Document)).id, cfg)
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=MustNotCall())  # its first job
    first_requests_done(factory)
    with factory() as session:
        waiting = session.get(Video, uuid.UUID(video_id))
        assert waiting.acquisition_status == "temporary_error"
        assert (waiting.transcript_attempts, waiting.next_retry_at is not None) == (0, True)
    later = datetime.now(UTC) + timedelta(seconds=1)
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 0  # still withdrawn
    with factory.begin() as session:
        session.scalar(select(Document)).enabled = True  # restored
    assert retry_transcripts(factory, cfg, {}, later)["retry"] == 1


def test_failed_whisper_run_on_a_video_that_became_ready_is_not_a_success(factory, cfg):
    from knowledge_rag.jobs import NOT_RUN

    video_id = blocked_video(factory, cfg, {})  # no text yet when Whisper starts

    class CaptionsThenFailure:
        def fetch(self, video_url, languages=None):
            acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
            raise TranscriptUnavailable("whisper_error", "Requested format is not available")

    result = acquire_transcript(
        factory, cfg, video_id, provider=CaptionsThenFailure(), source="whisper"
    )
    assert result == NOT_RUN


def test_download_errors_use_no_round_but_five_in_a_row_mean_whisper_is_broken(factory, cfg):
    from knowledge_rag.jobs import (
        WHISPER_DOWNLOAD,
        WHISPER_ROUNDS,
        enqueue,
        retry_transcripts,
        whisper_failing,
    )

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    error = FakeWhisper(("whisper_error", "Audio non scaricato: Requested format is not available"))
    with pytest.raises(RuntimeError, match=WHISPER_DOWNLOAD) as raised:
        acquire_transcript(factory, cfg, video_id, provider=error, source="whisper")
    long_ago = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = long_ago
        for n in range(WHISPER_ROUNDS):  # as many download failures as its rounds
            key = f"whisper:{video_id}:{n}" if n else f"whisper:{video_id}"
            job = enqueue(session, "whisper", {"video_id": video_id}, key)
            job.state, job.last_error = "failed", f"RuntimeError: {raised.value}"
            session.add(JobStep(job_id=job.id, attempt=5, state="failed", created_at=long_ago))
        _failed_whisper_jobs(session, f"RuntimeError: {raised.value}")
    with factory() as session:
        assert whisper_failing(session)  # e.g. yt-dlp out of date: broken for everyone
    queued = retry_transcripts(factory, cfg, config)
    assert queued["whisper"] == 1  # a trial: its download failures used none of its rounds


def test_whisper_upgrade_hit_by_a_temporary_error_is_retried(factory, cfg):
    video_id = blocked_video(factory, cfg, {})
    acquire_transcript(factory, cfg, video_id, provider=WithTranscript())  # automatic captions
    error = FakeWhisper(("whisper_error", "Audio non scaricato: HTTP Error 403: Forbidden"))
    with pytest.raises(RuntimeError):  # the job retries: the better text is still wanted
        acquire_transcript(factory, cfg, video_id, provider=error, source="whisper")


def test_filtered_item_compared_with_its_latest_analysis_only(factory, cfg):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("nnnnnnnnnnn", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())  # description item
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        # An analysis on the description, then one on the transcript (another model).
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
        with factory.begin() as session:
            session.scalar(select(Enrichment)).model = "altro-modello"
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        with factory.begin() as session:
            session.scalar(select(Item)).state = "new"  # e.g. reset after new interests
        enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 500}})
    with factory() as session:
        assert count(session, Enrichment) == 2
        assert session.scalar(select(Item)).state == "filtered"


def test_ritenta_refused_while_another_whisper_job_waits_for_the_video(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_job

    with factory.begin() as session:
        old = enqueue(session, "whisper", {"video_id": "v"}, "whisper:v")
        old.state = "failed"
        enqueue(session, "whisper", {"video_id": "v"}, "whisper:v:1")  # a later round waits
        old_id = old.id
    with factory.begin() as session, pytest.raises(ValueError):
        retry_job(session, old_id)


def test_whisper_crash_on_a_video_that_became_ready_is_not_a_success(factory, cfg):
    from knowledge_rag.jobs import NOT_RUN

    video_id = blocked_video(factory, cfg, {})

    class CaptionsThenCrash:
        def fetch(self, video_url, languages=None):
            acquire_transcript(factory, cfg, video_id, provider=HumanCaptions(), manual=True)
            raise RuntimeError("CUDA driver version is insufficient")

    assert (
        acquire_transcript(factory, cfg, video_id, provider=CaptionsThenCrash(), source="whisper")
        == NOT_RUN
    )


def test_queued_whisper_job_failing_while_whisper_is_broken_is_a_trial(factory, cfg):
    from knowledge_rag.jobs import enqueue, finish_job

    with factory.begin() as session:
        _failed_whisper_jobs(session)  # Whisper broke for everyone
        job = enqueue(session, "whisper", {"video_id": "q"}, "whisper:q")  # queued before
        job.attempts = cfg.max_job_attempts - 1
    claimed = claim_job(factory, cfg, only=("whisper",))
    finish_job(factory, cfg, claimed, RuntimeError("CUDA driver version is insufficient"))
    with factory() as session:
        ended = session.get(Job, claimed["id"])
        assert ended.state == "failed" and ended.payload == {"video_id": "q", "probe": True}


def test_circuit_breaker_does_not_bring_a_planned_retry_forward(factory, cfg):
    first, second = two_videos(factory, cfg)
    acquire_transcript(factory, cfg, first, provider=Blocked())
    planned = datetime.now(UTC) + timedelta(hours=12)
    with factory.begin() as session:
        crashed = session.get(Video, uuid.UUID(second))
        crashed.acquisition_status, crashed.next_retry_at = "temporary_error", planned
    acquire_transcript(factory, cfg, second, provider=MustNotCall())  # postponed
    with factory() as session:
        assert _utc(session.get(Video, uuid.UUID(second)).next_retry_at) == planned


def test_failed_retry_round_does_not_fail_the_sync(factory, cfg, monkeypatch):
    import knowledge_rag.jobs as jobs

    def broken(*args, **kwargs):
        raise RuntimeError("lock timeout")

    write_config(cfg, {})
    monkeypatch.setattr(jobs, "retry_transcripts", broken)
    jobs.run_sync(factory, cfg)  # no exception: channels are not fetched again


def test_failed_trial_uses_none_of_the_daily_checks(factory, cfg):
    from knowledge_rag.jobs import (
        WHISPER_DOWNLOAD,
        WHISPER_LATER_ROUNDS,
        enqueue,
        retry_transcripts,
    )

    config = {"whisper": {"enabled": True, "after_attempts": 1}}
    video_id = blocked_video(factory, cfg, config)
    long_ago = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = long_ago
        for n in range(WHISPER_LATER_ROUNDS):  # two weeks of failed trials
            key = f"whisper:{video_id}:{n}" if n else f"whisper:{video_id}"
            job = enqueue(session, "whisper", {"video_id": video_id, "probe": True}, key)
            job.state, job.last_error = "failed", f"RuntimeError: Whisper: {WHISPER_DOWNLOAD}"
            session.add(JobStep(job_id=job.id, attempt=5, state="failed", created_at=long_ago))
    assert retry_transcripts(factory, cfg, config)["whisper"] == 1  # still checked


def test_excluded_keyword_in_the_new_transcript_filters_the_item(factory, cfg):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("ooooooooooo", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())  # description item
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        acquire_transcript(factory, cfg, video_id, provider=WithTranscript())  # "agenti AI"
        config = {"enrichment": {"min_chars": 0}, "interests": {"exclude": ["agenti"]}}
        enrich_pending(factory, cfg, providers, config)
    with factory() as session:
        assert session.scalar(select(Item)).state == "filtered"


def test_queued_whisper_job_failing_for_its_own_video_is_not_a_trial(factory, cfg):
    from knowledge_rag.jobs import WHISPER_LATER, JobSkipped, enqueue, finish_job

    with factory.begin() as session:
        _failed_whisper_jobs(session)  # Whisper broke for everyone
        enqueue(session, "whisper", {"video_id": "q"}, "whisper:q")  # queued before
    claimed = claim_job(factory, cfg, only=("whisper",))
    finish_job(factory, cfg, claimed, JobSkipped(f"Whisper: {WHISPER_LATER}"))  # a live stream
    with factory() as session:
        assert session.get(Job, claimed["id"]).payload == {"video_id": "q"}


def test_ritenta_turns_a_failed_trial_into_a_real_attempt(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_job

    with factory.begin() as session:
        trial = enqueue(session, "whisper", {"video_id": "q", "probe": True}, "whisper:q")
        trial.state = "failed"
        trial_id = trial.id
    with factory.begin() as session:
        retry_job(session, trial_id)
    with factory() as session:
        # Not a trial any more; asked by the user (fetched again even over a text).
        assert session.get(Job, trial_id).payload == {"video_id": "q", "manual": True}


def test_whisper_job_runnable_only_recently_is_not_reported_as_stalled(factory, cfg):
    from knowledge_rag.jobs import enqueue, whisper_stalled

    write_config(cfg, {"whisper": {"enabled": True}})
    current = datetime.now(UTC)
    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.created_at = current - timedelta(days=2)  # queued long ago, Ritenta just now
        job.next_attempt_at = current - timedelta(minutes=5)
    assert not whisper_stalled(factory, cfg, current)
    assert whisper_stalled(factory, cfg, current + timedelta(hours=2))


def _never_asked_videos(factory, cfg, config, count):
    write_config(cfg, {"channels": [{"reference": "UCtest"}], **config})
    clips = [video(f"postponed{n:02d}", RECENT) for n in range(count)]
    sync_channels(factory, cfg, FakeMetadata(clips))
    first_requests_done(factory)
    long_ago = datetime.now(UTC) - timedelta(days=2)
    with factory.begin() as session:
        videos = session.scalars(select(Video)).all()
        for postponed in videos:  # postponed by the circuit breaker, never asked
            postponed.acquisition_status, postponed.transcript_attempts = "postponed", 0
            postponed.next_retry_at, postponed.last_blocked_at = long_ago, None
        videos[0].last_blocked_at = long_ago  # the block that postponed them, long over
        return [str(postponed.id) for postponed in videos]


def test_retries_off_first_requests_keep_batch_and_spacing(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"transcript_retry": {"enabled": False, "batch": 2, "spacing_seconds": 60}}
    _never_asked_videos(factory, cfg, config, 3)
    assert retry_transcripts(factory, cfg, config)["retry"] == 2
    with factory() as session:
        queued = session.scalars(
            select(Job).where(Job.kind == "transcript", Job.state == "pending")
        ).all()
        times = sorted(_utc(job.next_attempt_at) for job in queued)
        assert times[1] - times[0] == timedelta(seconds=60)


def test_retries_off_first_requests_wait_for_the_pause_after_a_block(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"transcript_retry": {"enabled": False}}
    ids = _never_asked_videos(factory, cfg, config, 2)
    with factory.begin() as session:
        session.get(Video, uuid.UUID(ids[0])).last_blocked_at = datetime.now(UTC)
    queued = retry_transcripts(factory, cfg, config)
    assert queued["retry"] == 0 and queued["paused_until"]


def test_transcriber_runs_nothing_while_config_is_unreadable(factory, cfg):
    from knowledge_rag.jobs import enqueue, transcriber

    cfg.config_file.write_text("whisper: [enabled: true\n", encoding="utf-8")  # a typo
    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job_id = job.id
    transcriber(factory, cfg, once=True)
    with factory() as session:
        ended = session.get(Job, job_id)
        assert ended.state == "pending" and ended.attempts == 0  # waits, uses nothing


def test_circuit_breaker_also_works_with_retries_off(factory, cfg):
    first, second = two_videos(factory, cfg, {"transcript_retry": {"enabled": False}})
    acquire_transcript(factory, cfg, first, provider=Blocked())
    acquire_transcript(factory, cfg, second, provider=MustNotCall())  # not asked in the pause
    with factory() as session:
        assert session.get(Video, uuid.UUID(second)).acquisition_status == "postponed"


def test_transcripts_command_shows_the_pause_with_retries_off(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    import knowledge_rag.cli as cli

    video_id = blocked_video(factory, cfg, {"transcript_retry": {"enabled": False}})
    with factory.begin() as session:
        postponed = session.get(Video, uuid.UUID(video_id))
        postponed.acquisition_status, postponed.transcript_attempts = "postponed", 0
        postponed.next_retry_at = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
        postponed.last_blocked_at = datetime(2026, 12, 10, 9, 30, tzinfo=UTC)
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    result = CliRunner().invoke(cli.app, ["transcripts"])
    assert "prossimo riprovo: 10/12 13:30" in result.output


def test_digest_leaves_out_a_filtered_item_put_back_in_the_queue(factory, cfg):
    from knowledge_rag.radar import reset_items
    from knowledge_rag.weekly import week_items

    seed_items(factory, cfg, ["Agent framework"])
    with factory.begin() as session:
        item = session.scalar(select(Item))
        item.published_at = datetime(2026, 12, 2, 12, tzinfo=UTC)  # Wednesday of 2026-W49
        item.state = "filtered"  # its latest analysis was rejected (e.g. excluded keyword)
        session.add(
            Enrichment(
                item_id=item.id,
                summary="s",
                novelty="update",
                relevance=0.9,
                model="m",
                prompt_version="v",
            )
        )
    with factory.begin() as session:
        assert reset_items(session) == 1  # e.g. after changing interests
    with factory() as session:
        assert session.scalar(select(Item)).state == "new"
        assert not week_items(session, "2026-W49")


def test_whisper_job_that_breaks_the_health_check_still_uses_its_round(factory, cfg):
    from knowledge_rag.jobs import enqueue, finish_job

    with factory.begin() as session:
        _failed_whisper_jobs(session, count=4)  # four other videos failed
        job = enqueue(session, "whisper", {"video_id": "q"}, "whisper:q")
        job.attempts = cfg.max_job_attempts - 1
    claimed = claim_job(factory, cfg, only=("whisper",))
    finish_job(factory, cfg, claimed, RuntimeError("CUDA out of memory"))  # its own audio
    with factory() as session:
        ended = session.get(Job, claimed["id"])
        assert ended.state == "failed" and ended.payload == {"video_id": "q"}


def test_short_new_text_does_not_bring_back_an_analysis_already_filtered(factory, cfg):
    from knowledge_rag.radar import reset_items

    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("hhhhhhhhhhh", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        assert enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})["enriched"]
        acquire_transcript(factory, cfg, video_id, provider=WithTranscript())
        with factory.begin() as session:
            session.scalar(select(Item)).state = "filtered"  # e.g. an excluded keyword
            reset_items(session)  # put back in the queue (new interests)
        enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 500}})
    with factory() as session:
        assert session.scalar(select(Item)).state == "filtered"


def test_filtered_item_whose_new_analysis_failed_stays_out(factory, cfg):
    from knowledge_rag.radar import reset_items
    from knowledge_rag.weekly import week_items

    seed_items(factory, cfg, ["Agent framework"])
    with factory.begin() as session:
        item = session.scalar(select(Item))
        item.published_at = datetime.now(UTC) - timedelta(days=1)
        item.state = "filtered"
        session.add(
            Enrichment(
                item_id=item.id,
                summary="s",
                novelty="update",
                relevance=0.9,
                model="m",
                prompt_version="v",
            )
        )
    with factory.begin() as session:
        reset_items(session)
        session.scalar(select(Item)).state = "error"  # the new analysis failed
    with factory() as session:
        week = datetime.now(UTC) - timedelta(days=1)
        assert not week_items(session, f"{week.isocalendar()[0]}-W{week.isocalendar()[1]:02d}")
        assert not radar_rows(session)


def test_whisper_trial_respects_a_batch_of_zero(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    config = {"whisper": {"enabled": True, "after_attempts": 1, "batch": 0}}
    video_id = blocked_video(factory, cfg, config)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.last_blocked_at = datetime.now(UTC) - timedelta(days=3)
        _failed_whisper_jobs(session)  # Whisper broke for everyone
    assert retry_transcripts(factory, cfg, config)["whisper"] == 0


def test_new_text_arriving_during_an_analysis_is_analysed_again(factory, cfg, monkeypatch):
    cfg = anthropic_cfg(cfg)
    write_config(cfg, {"channels": [{"reference": "UCtest"}]})
    sync_channels(factory, cfg, FakeMetadata([video("iiiiiiiiiii", RECENT)]))
    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    acquire_transcript(factory, cfg, video_id, provider=NoTranscript())  # description item
    original = Providers.complete

    def transcript_arrives_meanwhile(self, *args, **kwargs):
        # The transcriber (another service) saves the transcript while the model reads.
        acquire_transcript(factory, cfg, video_id, provider=WithTranscript(), manual=True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Providers, "complete", transcript_arrives_meanwhile)
    with httpx.Client(transport=httpx.MockTransport(anthropic_handler([]))) as client:
        providers = Providers(cfg, factory, client)
        enrich_pending(factory, cfg, providers, {"enrichment": {"min_chars": 0}})
    with factory() as session:
        item = session.scalar(select(Item))
        assert item.state == "new" and item.text is None  # waits for the full transcript


def test_runner_alive_after_the_sweep_still_records_its_success(factory, cfg):
    from knowledge_rag.jobs import enqueue, finish_job

    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.attempts = cfg.max_job_attempts - 1
    claimed = claim_job(factory, cfg, only=("whisper",))
    with factory.begin() as session:  # heartbeat lost for a while (database restart)
        session.get(Job, claimed["id"]).lease_until = datetime.now(UTC) - timedelta(minutes=1)
    claim_job(factory, cfg, only=("whisper",))  # the sweep: "Interrotto senza risultato"
    finish_job(factory, cfg, claimed, RuntimeError("late failure"))
    with factory() as session:
        assert session.get(Job, claimed["id"]).last_error == "Interrotto senza risultato"
    finish_job(factory, cfg, claimed)  # the work was done after all
    with factory() as session:
        ended = session.get(Job, claimed["id"])
        assert ended.state == "done" and ended.last_error is None


def test_video_blocked_with_retries_off_is_retried_once_they_are_on(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {"transcript_retry": {"enabled": False}})
    acquire_transcript(factory, cfg, video_id, provider=Blocked())
    long_ago = datetime.now(UTC) - timedelta(days=3)
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        assert blocked.next_retry_at is None  # retries off: nothing planned
        blocked.last_attempt_at = blocked.last_blocked_at = long_ago
    assert retry_transcripts(factory, cfg, {"transcript_retry": {"enabled": True}})["retry"] == 1


def test_audio_block_reported_after_the_sweep_still_pauses_the_transcriber(factory, cfg):
    from knowledge_rag.jobs import WHISPER_BLOCKED, enqueue, finish_job, whisper_paused_until

    write_config(cfg, {})
    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.attempts = cfg.max_job_attempts - 1
    claimed = claim_job(factory, cfg, only=("whisper",))
    with factory.begin() as session:  # heartbeat lost for a while
        session.get(Job, claimed["id"]).lease_until = datetime.now(UTC) - timedelta(minutes=1)
    claim_job(factory, cfg, only=("whisper",))  # the sweep
    finish_job(factory, cfg, claimed, RuntimeError(f"Whisper: {WHISPER_BLOCKED}"))
    assert whisper_paused_until(factory, cfg)


def test_retries_that_ended_without_a_result_do_not_fill_the_batch(factory, cfg):
    from knowledge_rag.jobs import enqueue, retry_transcripts

    config = {"transcript_retry": {"batch": 1}}
    ids = _never_asked_videos(factory, cfg, config, 3)
    with factory.begin() as session:
        for video_id in ids[:2]:  # their retry kept crashing: counted, not asked again now
            due = session.get(Video, uuid.UUID(video_id))
            due_at = int(_utc(due.next_retry_at).timestamp())
            ended = enqueue(
                session, "transcript", {"video_id": video_id}, f"transcript:{video_id}:0:{due_at}"
            )
            ended.state = "failed"
    assert retry_transcripts(factory, cfg, config)["retry"] == 1


def test_lowered_max_attempts_stops_retries_already_planned(factory, cfg):
    from knowledge_rag.jobs import retry_transcripts

    video_id = blocked_video(factory, cfg, {})
    with factory.begin() as session:
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 4
        blocked.next_retry_at = datetime.now(UTC) - timedelta(minutes=1)
    config = {"transcript_retry": {"max_attempts": 3}}
    assert retry_transcripts(factory, cfg, config)["retry"] == 0


def test_whisper_job_left_running_by_a_stopped_transcriber_is_reported(factory, cfg):
    from knowledge_rag.jobs import enqueue, whisper_stalled

    write_config(cfg, {"whisper": {"enabled": True}})
    current = datetime.now(UTC)
    with factory.begin() as session:
        job = enqueue(session, "whisper", {"video_id": "x"}, "whisper:x")
        job.state, job.lease_until = "running", current - timedelta(hours=2)
    assert whisper_stalled(factory, cfg, current)


def test_transcripts_command_shows_a_retry_planned_at_the_next_round(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    import knowledge_rag.cli as cli

    video_id = blocked_video(factory, cfg, {})
    with factory.begin() as session:  # blocked while retries were off
        blocked = session.get(Video, uuid.UUID(video_id))
        blocked.acquisition_status, blocked.transcript_attempts = "blocked", 1
        blocked.next_retry_at = None
        blocked.last_attempt_at = datetime(2026, 12, 10, 4, 0, tzinfo=UTC)  # + 6 hours
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    result = CliRunner().invoke(cli.app, ["transcripts"])
    assert "prossimo riprovo: 10/12 11:00" in result.output, result.output
