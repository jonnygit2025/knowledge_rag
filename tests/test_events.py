"""Weekly events: pure helpers, then the full flow against the database with a fake LLM."""

import json
from datetime import UTC, date, datetime

import httpx
import pydantic
import pytest
from sqlalchemy import func, select

from knowledge_rag.enrichment import EnrichmentError
from knowledge_rag.events import (
    group_system_prompt,
    parse_explanation,
    parse_groups,
    previous_week,
    render_digest,
    slugify,
    week_bounds,
    week_title,
)
from knowledge_rag.models import (
    Document,
    Enrichment,
    Event,
    EventItem,
    Feed,
    Item,
    Notification,
    ProviderCall,
)
from knowledge_rag.providers import (
    MAX_INVALID_RETRIES,
    BudgetExceeded,
    ProviderCallFailed,
    Providers,
)
from knowledge_rag.storage import save_document
from knowledge_rag.weekly import (
    build_week,
    candidates,
    digest_settings,
    group_week,
    is_pre_release,
    send_digest,
)


# ------------------------------------------------------------------------------- pure
def test_week_bounds_follow_rome_time():
    start, end = week_bounds("2026-W49")
    assert start == datetime(2026, 11, 29, 23, 0, tzinfo=UTC)  # Monday 30/11 00:00 CET
    assert (end - start).days == 7
    assert previous_week(date(2026, 12, 7)) == "2026-W49"
    assert week_title("2026-W49") == "settimana 49 (30 novembre – 6 dicembre 2026)"
    with pytest.raises(ValueError):
        week_bounds("2026-49")


def test_slugify():
    assert slugify("Qwen3-OCR: nuovo modello è uscito!") == "qwen3-ocr-nuovo-modello-e-uscito"
    assert slugify("!!!") == "evento"


def test_parse_groups_drops_invalid_and_duplicate_numbers():
    output = json.dumps(
        {
            "events": [
                {"slug": "Qwen OCR", "title": "Qwen OCR", "items": [1, 2, 9]},
                {"slug": "qwen-ocr", "title": "Altro", "items": [2, 3]},
                {"slug": "vuoto", "title": "Vuoto", "items": [1]},
                {"title": "", "items": [4]},
            ]
        }
    )
    groups = parse_groups("testo prima " + output, 4)
    assert groups == [
        {"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1, 2]},
        {"slug": "qwen-ocr-2", "title": "Altro", "items": [3]},
    ]


def test_parse_groups_tolerates_trailing_commas():
    # The W50 answer: "items": [],} made the whole grouping fail.
    output = (
        '```json\n{"events": [\n'
        '{"slug": "a", "title": "A, B", "items": [1, 2,]},\n'
        '{"slug": "vuoto", "title": "Vuoto", "items": [],},\n'
        '{"slug": "c", "title": "Con ,} nel testo", "items": [3]},\n'
        "]}\n```"
    )
    groups = parse_groups(output, 3)
    assert [(g["slug"], g["title"], g["items"]) for g in groups] == [
        ("a", "A, B", [1, 2]),
        ("c", "Con ,} nel testo", [3]),
    ]


def test_parse_groups_rejects_json_that_is_not_only_a_trailing_comma():
    with pytest.raises(EnrichmentError, match="Invalid JSON"):
        parse_groups("{'events': [{'slug': 'a', 'title': 'A', 'items': [1]}]}", 1)


def test_parse_explanation_removes_invalid_citations():
    output = json.dumps(
        {
            "one_liner": "Nuovo modello OCR [1].",
            "what": "Un modello [1] [7].",
            "how_to_start": "Vedi il repository [2].",
        }
    )
    value = parse_explanation(output, 2)
    assert value["one_liner"] == "Nuovo modello OCR."
    assert value["what"] == "Un modello [1] ."
    assert value["how_to_start"] == "Vedi il repository [2]."
    with pytest.raises(EnrichmentError):
        parse_explanation(json.dumps({"one_liner": "x"}), 1)


def test_group_prompt_puts_every_item_on_the_same_story_in_its_event():
    prompt = group_system_prompt(7)
    assert "Al massimo 7 eventi" in prompt
    assert "va messa in quell'evento, anche se minore" in prompt
    assert "Restano fuori solo le notizie minori che non appartengono a nessun evento" in prompt


def test_pre_release_only_for_github_release_items():
    feed = "https://github.com/ollama/ollama/releases.atom"
    page = "https://github.com/vllm-project/vllm/releases/tag/"

    def item(title, url=""):
        return Item(title=title, url=url)

    assert is_pre_release(item("v0.40.22-rc2"), feed)
    assert is_pre_release(item("v5.0.0rc1"), feed)
    assert is_pre_release(item("1.2.0-beta"), feed)
    assert is_pre_release(item("v0.3.0-alpha.1"), feed)
    assert is_pre_release(item("2.1.dev0"), feed)
    assert is_pre_release(item("Release notes", page + "v0.11.0rc3"), None)
    assert is_pre_release(item("Release notes", page + "v2.0.0-rc1/#highlights"), None)
    assert not is_pre_release(item("v0.40.22"), feed)
    assert not is_pre_release(item("v4.57.0: Qwen3-VL, DeepSeek-V3.2"), feed)
    assert not is_pre_release(item("v4.58.0: Qwen3-Preview, Gemma3-beta support"), feed)
    assert not is_pre_release(item("Qwen3-Preview released", page + "v4.58.0"), None)
    assert not is_pre_release(item("v0.12.0", page + "v0.12.0"), None)
    # Ordinary titles are never release items, whatever they say.
    assert not is_pre_release(item("Strategic RC planning"), "https://blog.example/feed")
    assert not is_pre_release(item("Model v2.0-beta announced"), None)


def test_render_digest_links_events():
    events = [
        {
            "slug": "qwen-ocr",
            "title": "Qwen OCR",
            "explanation": {"one_liner": "Nuovo OCR."},
            "source_count": 3,
        }
    ]
    others = [{"title": "Altro", "url": "https://x.example", "source": "TLDR", "summary": "s"}]
    text = render_digest("2026-W49", events, others, lambda s: f"../events/{s}/EVENT.md")
    assert "1. **[Qwen OCR](../events/qwen-ocr/EVENT.md)**" in text
    assert "Nuovo OCR." in text
    assert "- [Altro](https://x.example) — TLDR: s" in text


# ---------------------------------------------------------------------- database flow
IN_WEEK = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)


class FakeLLM:
    """Answers grouping and explanation prompts; counts calls like a billed provider."""

    llm_enabled = True

    def __init__(self, groups, budget_after=None):
        self.groups, self.calls, self.budget_after = groups, [], budget_after

    def complete(self, system, user, max_tokens=800, purpose=None, model=None, validate=None):
        if self.budget_after is not None and len(self.calls) >= self.budget_after:
            raise BudgetExceeded("Monthly budget reached")
        self.calls.append((purpose, user))
        if purpose == "event_grouping":
            return json.dumps({"events": self.groups})
        return json.dumps(
            {
                "one_liner": "Spiegazione breve.",
                "what": "Cos'è [1].",
                "new": "Novità [1].",
                "how_to_start": "Installa dal repository [2].",
                "why": "Utile.",
                "caveats": "",
            }
        )


def add_item(session, cfg, key, title, relevance, url="", kind="newsletter_story", entities=()):
    document, version = save_document(
        session,
        cfg,
        {
            "source_key": f"test:{key}",
            "source_type": "rss_article",
            "title": title,
            "url": url,
            "text": f"{title}. Testo della fonte.",
            "metadata": {},
        },
    )
    item = Item(
        item_key=key,
        kind=kind,
        document_id=document.id,
        title=title,
        url=url,
        text=f"{title}. Testo della notizia.",
        source_name="TLDR AI",
        published_at=IN_WEEK,
        state="enriched",
    )
    session.add(item)
    session.flush()
    session.add(
        Enrichment(
            item_id=item.id,
            version_id=version.id,
            summary=f"Riassunto di {title}",
            novelty="announcement",
            topics=[],
            entities=list(entities),
            relevance=relevance,
            model="m",
            prompt_version="p",
        )
    )
    return item


def fake_read(url):
    return {
        "source_key": f"web:{url}",
        "source_type": "github_readme",
        "title": "qwen/ocr — README",
        "url": url,
        "text": "pip install qwen-ocr",
        "metadata": {},
    }


def seed(factory, cfg):
    with factory.begin() as session:
        add_item(
            session,
            cfg,
            "a",
            "Qwen OCR released",
            0.9,
            "https://news.example/qwen",
            entities=[{"name": "Qwen OCR", "type": "model", "url": "https://github.com/qwen/ocr"}],
        )
        add_item(session, cfg, "b", "Qwen OCR benchmark", 0.8, "https://blog.example/b")
        add_item(session, cfg, "c", "Minor tool", 0.6, "https://minor.example")
        add_item(session, cfg, "d", "Irrelevant", 0.1, "https://irrelevant.example")


def test_build_week_writes_digest_and_event_files(factory, cfg, tmp_path):
    cfg.radar_dir = tmp_path / "radar"
    seed(factory, cfg)
    llm = FakeLLM([{"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1, 2]}])
    report = build_week(factory, cfg, llm, {}, "2026-W49", read=fake_read)
    assert report == {"week": "2026-W49", "events": 1, "explained": 1, "errors": 0, "stopped": None}
    # Only items above min_relevance (0.5) reach the model.
    grouping = llm.calls[0][1]
    assert "Irrelevant" not in grouping and "Minor tool" in grouping
    digest = (cfg.radar_dir / "digests" / "2026-W49.md").read_text(encoding="utf-8")
    assert "[Qwen OCR](../events/qwen-ocr/EVENT.md)" in digest
    assert "Minor tool" in digest  # not grouped: listed under "Altre notizie"
    event_md = (cfg.radar_dir / "events" / "qwen-ocr" / "EVENT.md").read_text(encoding="utf-8")
    assert "## Come iniziare" in event_md and "Installa dal repository [2]." in event_md
    sources = sorted((cfg.radar_dir / "events" / "qwen-ocr" / "sources").iterdir())
    # Two items + the README and the original articles fetched as primary sources.
    assert len(sources) >= 3
    assert any("pip install qwen-ocr" in p.read_text(encoding="utf-8") for p in sources)
    assert (cfg.radar_dir / "README.md").exists()

    # Same data again: nothing is explained again, files are identical.
    calls = len(llm.calls)
    build_week(factory, cfg, llm, {}, "2026-W49", read=fake_read)
    assert [c[0] for c in llm.calls[calls:]] == ["event_grouping"]
    assert (cfg.radar_dir / "digests" / "2026-W49.md").read_text(encoding="utf-8") == digest


def test_regrouping_replaces_week_memberships(factory, cfg, tmp_path):
    cfg.radar_dir = tmp_path / "radar"
    seed(factory, cfg)
    build_week(
        factory,
        cfg,
        FakeLLM([{"slug": "primo", "title": "Primo", "items": [1, 2]}]),
        {},
        "2026-W49",
        read=fake_read,
    )
    build_week(
        factory,
        cfg,
        FakeLLM([{"slug": "secondo", "title": "Secondo", "items": [1]}]),
        {},
        "2026-W49",
        read=fake_read,
    )
    with factory() as session:
        assert [e.slug for e in session.scalars(select(Event))] == ["secondo"]
        assert session.scalar(select(func.count()).select_from(EventItem)) == 1


def test_budget_stop_still_writes_digest(factory, cfg, tmp_path):
    cfg.radar_dir = tmp_path / "radar"
    seed(factory, cfg)
    llm = FakeLLM([{"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1, 2]}], budget_after=1)
    report = build_week(factory, cfg, llm, {}, "2026-W49", read=fake_read)
    assert report["stopped"] and report["explained"] == 0
    event_md = (cfg.radar_dir / "events" / "qwen-ocr" / "EVENT.md").read_text(encoding="utf-8")
    assert "Spiegazione non ancora generata" in event_md
    assert "Riassunto di Qwen OCR released" in event_md


def test_send_digest_once_per_recipient(factory, cfg, tmp_path):
    cfg.radar_dir = tmp_path / "radar"
    cfg.smtp_host, cfg.mail_to = "smtp.example", "a@example.com, b@example.com"
    cfg.radar_public_url = "https://github.com/o/r/blob/main/radar"
    seed(factory, cfg)
    build_week(
        factory,
        cfg,
        FakeLLM([{"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1]}]),
        {},
        "2026-W49",
        read=fake_read,
    )
    sent = []

    def sender(cfg, recipients, subject, text, html):
        sent.append((recipients, subject, text))

    assert send_digest(factory, cfg, "2026-W49", sender=sender) == {"sent": 2, "skipped": 0}
    assert send_digest(factory, cfg, "2026-W49", sender=sender) == {"sent": 0, "skipped": 2}
    recipients, subject, text = sent[0]
    assert recipients == ["a@example.com", "b@example.com"]
    assert subject.startswith("Radar — settimana 49")
    assert "1. Qwen OCR" in text
    assert "https://github.com/o/r/blob/main/radar/events/qwen-ocr/EVENT.md" in text
    with factory() as session:
        assert {n.state for n in session.scalars(select(Notification))} == {"sent"}


def test_send_digest_failure_is_recorded(factory, cfg, tmp_path):
    cfg.radar_dir = tmp_path / "radar"
    cfg.smtp_host, cfg.mail_to = "smtp.example", "a@example.com"
    build_week(factory, cfg, FakeLLM([]), {}, "2026-W49", read=fake_read)

    def broken(*args):
        raise OSError("connection refused")

    with pytest.raises(OSError):
        send_digest(factory, cfg, "2026-W49", sender=broken)
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "error" and "connection refused" in note.last_error
        assert session.scalar(select(func.count()).select_from(Document)) == 0


def _feed(session, url, name):
    feed = Feed(url=url, name=name)
    session.add(feed)
    session.flush()
    return feed


def test_candidates_leave_out_pre_releases_and_repeated_releases(factory, cfg):
    with factory.begin() as session:
        releases = _feed(session, "https://github.com/ollama/ollama/releases.atom", "Ollama")
        for key, title, relevance in (
            ("r1", "v0.40.22-rc2", 0.9),
            ("r2", "v0.40.22", 0.7),
            ("r3", "v0.40.22", 0.8),  # same release twice in the feed: the best one stays
        ):
            item = add_item(session, cfg, key, title, relevance)
            item.feed_id, item.source_name = releases.id, "Ollama"
        add_item(session, cfg, "n1", "Strategic RC planning", 0.6)
        # Not releases: same title and same source are still different stories.
        add_item(session, cfg, "n2", "Quick Links", 0.95)
        add_item(session, cfg, "n3", "Quick Links", 0.85)
        add_item(session, cfg, "n4", "", 0.75)
        add_item(session, cfg, "n5", "", 0.65)
    with factory() as session:
        rows = candidates(session, "2026-W49", digest_settings({}))
        got = [(i.title, i.source_name, e.relevance) for i, e in rows]
    assert got == [
        ("Quick Links", "TLDR AI", 0.95),
        ("Quick Links", "TLDR AI", 0.85),
        ("v0.40.22", "Ollama", 0.8),
        ("", "TLDR AI", 0.75),
        ("", "TLDR AI", 0.65),
        ("Strategic RC planning", "TLDR AI", 0.6),
    ]


def test_repeated_releases_are_matched_by_url_not_by_title(factory, cfg):
    tag = "https://github.com/ollama/ollama/releases/tag/"
    nightly = "https://github.com/o/n/releases/tag/"
    with factory.begin() as session:
        ollama = _feed(session, "https://github.com/ollama/ollama/releases.atom", "Ollama")
        other = _feed(session, "https://github.com/o/n/releases.atom", "Nightly")
        for key, feed, title, url, relevance in (
            # Same title, different tags: the rc1 is a pre-release (by its tag) and leaves.
            ("o1", ollama, "v0.40.22", tag + "v0.40.22-rc1", 0.9),
            ("o2", ollama, "v0.40.22", tag + "v0.40.22", 0.8),
            # The same URL listed twice (query, fragment, slash differ): one stays.
            ("o3", ollama, "v0.40.21", tag + "v0.40.21?x=1", 0.7),
            ("o4", ollama, "v0.40.21 again", tag + "v0.40.21/#notes", 0.6),
            # Different releases with the same title: both stay.
            ("n1", other, "Release", nightly + "2026-12-01", 0.5),
            ("n2", other, "Release", nightly + "2026-12-02", 0.5),
        ):
            item = add_item(session, cfg, key, title, relevance, url)
            item.feed_id, item.source_name = feed.id, feed.name
    with factory() as session:
        rows = candidates(session, "2026-W49", digest_settings({}))
        got = sorted((i.title, i.url) for i, _ in rows)
    assert got == [
        ("Release", nightly + "2026-12-01"),
        ("Release", nightly + "2026-12-02"),
        ("v0.40.21", tag + "v0.40.21?x=1"),
        ("v0.40.22", tag + "v0.40.22"),
    ]


def test_candidates_leave_out_items_of_feeds_removed_from_the_config(factory, cfg):
    with factory.begin() as session:
        kept = _feed(session, "https://blog.example/feed", "Blog")
        removed = _feed(session, "https://medium.com/feed/tag/ai", "Medium")
        disabled = _feed(session, "https://old.example/feed", "Old")
        for key, feed in (("k", kept), ("m", removed), ("d", disabled)):
            item = add_item(session, cfg, key, f"Notizia {feed.name}", 0.8)
            item.feed_id, item.source_name = feed.id, feed.name
        add_item(session, cfg, "v", "Video senza feed", 0.7, kind="video")
    config = {
        "feeds": [
            {"name": "Blog", "url": "https://blog.example/feed"},
            {"name": "Old", "url": "https://old.example/feed", "enabled": False},
        ]
    }
    with factory() as session:
        titles = [i.title for i, _ in candidates(session, "2026-W49", digest_settings(config))]
        assert titles == ["Notizia Blog", "Video senza feed"]
        # No feeds in the config (e.g. a bare test config): nothing is left out.
        assert len(candidates(session, "2026-W49", digest_settings({}))) == 4


def grouping_provider(cfg, factory, answers, requests):
    """A real Providers (billing, cache) on a fake Anthropic API answering `answers` in order."""

    def handler(request):
        requests.append(json.loads(request.content))
        text = answers[min(len(requests), len(answers)) - 1]
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": text}],
                "usage": {"input_tokens": 1000, "output_tokens": 100},
            },
        )

    cfg = cfg.model_copy(
        update={
            "llm_provider": "anthropic",
            "llm_model": "claude-haiku-5-5",
            "anthropic_api_key": pydantic.SecretStr("test-key"),
            "monthly_budget_eur": 1.0,
        }
    )
    return cfg, Providers(cfg, factory, httpx.Client(transport=httpx.MockTransport(handler)))


GOOD_GROUPING = json.dumps({"events": [{"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1, 2]}]})
# Not a trailing comma: really invalid, the parser must not guess.
BROKEN_GROUPING = '{"events": [{"slug": "qwen-ocr", "title": "Qwen OCR", "items": [1, 2]'


def test_invalid_grouping_is_not_cached_and_is_asked_again(factory, cfg):
    seed(factory, cfg)
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [BROKEN_GROUPING, GOOD_GROUPING], requests)
    with pytest.raises(EnrichmentError):
        group_week(factory, cfg, providers, {}, "2026-W49")
    # Re-running the same week with the same prompt asks the model again.
    assert group_week(factory, cfg, providers, {}, "2026-W49") == 1
    assert len(requests) == 2
    assert requests[0] == requests[1]
    with factory() as session:
        calls = {c.state: c for c in session.scalars(select(ProviderCall))}
        assert set(calls) == {"invalid", "done"}
        # The discarded answer was paid: its cost still counts against the budget.
        assert calls["invalid"].cost_eur > 0
        assert calls["invalid"].cache_key != calls["done"].cache_key


def test_invalid_answer_already_in_cache_is_dropped_on_next_run(factory, cfg):
    # An unparsable answer cached before this fix (the W50 case) does not block the week.
    seed(factory, cfg)
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [BROKEN_GROUPING, GOOD_GROUPING], requests)
    providers.complete("s", "u", purpose="event_grouping")  # cached, never validated
    assert providers.complete("s", "u", purpose="event_grouping") == BROKEN_GROUPING
    with pytest.raises(EnrichmentError):
        providers.complete(
            "s", "u", purpose="event_grouping", validate=lambda t: parse_groups(t, 2)
        )
    assert len(requests) == 1
    text = providers.complete(
        "s", "u", purpose="event_grouping", validate=lambda t: parse_groups(t, 2)
    )
    assert text == GOOD_GROUPING and len(requests) == 2


def test_invalid_answers_stop_after_the_retry_limit(factory, cfg):
    # An answer invalid every time (e.g. always cut by max_tokens) is not paid forever.
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [BROKEN_GROUPING], requests)

    def ask():
        return providers.complete(
            "s", "u", purpose="event_grouping", validate=lambda t: parse_groups(t, 2)
        )

    for _ in range(MAX_INVALID_RETRIES + 1):
        with pytest.raises(EnrichmentError):
            ask()
    assert len(requests) == MAX_INVALID_RETRIES + 1
    with pytest.raises(ProviderCallFailed):
        ask()
    assert len(requests) == MAX_INVALID_RETRIES + 1  # no new paid call
    with factory() as session:
        calls = session.scalars(select(ProviderCall)).all()
        states = sorted(c.state for c in calls)
        assert states == ["failed"] + ["invalid"] * MAX_INVALID_RETRIES
        assert all(c.cost_eur > 0 for c in calls)  # every paid answer counts in the budget


def test_validator_bug_does_not_discard_a_paid_answer(factory, cfg):
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [GOOD_GROUPING], requests)

    def buggy(text):
        raise TypeError("bug in the validator")

    with pytest.raises(TypeError):
        providers.complete("s", "u", purpose="event_grouping", validate=buggy)
    # The answer stays cached: the next run reuses it without paying again.
    assert providers.complete("s", "u", purpose="event_grouping") == GOOD_GROUPING
    assert len(requests) == 1
    with factory() as session:
        assert [c.state for c in session.scalars(select(ProviderCall))] == ["done"]


def test_parse_groups_without_text_is_a_validation_error():
    with pytest.raises(EnrichmentError):
        parse_groups(None, 1)


def test_failed_grouping_still_writes_the_digest(factory, cfg, tmp_path):
    seed(factory, cfg)
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [BROKEN_GROUPING], requests)
    cfg.radar_dir = tmp_path / "radar"
    reports = [
        build_week(factory, cfg, providers, {}, "2026-W49", read=fake_read)
        for _ in range(MAX_INVALID_RETRIES + 2)
    ]
    assert all(r["stopped"] for r in reports)  # never raises
    assert len(requests) == MAX_INVALID_RETRIES + 1
    assert "provider_calls" in reports[-1]["stopped"]
    assert reports[-1]["events"] == 0
    assert (cfg.radar_dir / "digests" / "2026-W49.md").exists()


def test_parse_groups_rejects_events_that_are_not_a_list():
    with pytest.raises(EnrichmentError):
        parse_groups(json.dumps({"events": 5}), 3)
    # An event whose items are not a list is skipped, not a crash.
    text = json.dumps({"events": [{"slug": "a", "title": "A", "items": 3}]})
    assert parse_groups(text, 3) == []


def test_discard_leaves_a_row_another_run_has_already_replaced(factory, cfg):
    requests = []
    cfg, providers = grouping_provider(cfg, factory, [GOOD_GROUPING], requests)
    assert providers.complete("s", "u", purpose="event_grouping") == GOOD_GROUPING
    with factory() as session:
        call = session.scalar(select(ProviderCall))
        key, stored = call.cache_key, call.result
    # A stale answer (not the one stored now) failing validation does not touch the row.
    providers._discard(key, {"content": [{"type": "text", "text": "old broken answer"}]})
    with factory.begin() as session:
        call = session.scalar(select(ProviderCall))
        assert (call.state, call.cache_key) == ("done", key)
        call.state = "reserved"  # another run is asking again under the same key
    providers._discard(key, stored)
    with factory() as session:
        call = session.scalar(select(ProviderCall))
        assert (call.state, call.cache_key) == ("reserved", key)
