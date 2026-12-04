"""Weekly events: pure helpers, then the full flow against the database with a fake LLM."""

import json
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from knowledge_rag.enrichment import EnrichmentError
from knowledge_rag.events import (
    parse_explanation,
    parse_groups,
    previous_week,
    render_digest,
    slugify,
    week_bounds,
    week_title,
)
from knowledge_rag.models import Document, Enrichment, Event, EventItem, Item, Notification
from knowledge_rag.providers import BudgetExceeded
from knowledge_rag.storage import save_document
from knowledge_rag.weekly import build_week, send_digest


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

    def complete(self, system, user, max_tokens=800, purpose=None, model=None):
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
