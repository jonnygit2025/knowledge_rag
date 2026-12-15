import base64
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from streamlit.testing.v1 import AppTest

from knowledge_rag import backlog
from knowledge_rag.jobs import load_demo
from knowledge_rag.models import Digest, Event, Notification


def test_ui_pages_render(factory, cfg, monkeypatch):
    import knowledge_rag.config
    import knowledge_rag.db

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    load_demo(factory, cfg)
    backlog.save(
        cfg.backlog_file,
        [
            {
                "id": "B-001",
                "titolo": "Voce di prova",
                "tipo": "problema",
                "stato": "aperto",
                "priorita": "alta",
                "difficolta": "bassa",
                "descrizione": "Riga uno\nRiga due",
            }
        ],
    )
    with factory.begin() as session:
        session.add(Digest(week="2026-W49", content="# Radar\n\n1. [Evento](../events/e/EVENT.md)"))
        session.add(
            Notification(week="2026-W49", channel="email", recipient="a@example.com", state="sent")
        )
    path = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path), default_timeout=15).run()
    assert not app.exception
    for page in (
        "Digest",
        "Archivio",
        "Grafo",
        "Chat",
        "Elaborazioni",
        "Problematiche e miglioramenti",
        "Design",
        "Configurazione",
    ):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f"UI page failed: {page}"


def test_design_pdf_preview_and_test_pdf(factory, cfg, monkeypatch):
    import knowledge_rag.config
    import knowledge_rag.db
    import knowledge_rag.report

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    path = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Design").run()
    assert not app.exception
    assert any("Nessun digest" in info.value for info in app.info)
    with factory.begin() as session:
        session.add(Digest(week="2026-W48", content="# Radar"))
        session.add(Digest(week="2026-W49", content="# Radar"))
    app.run()
    assert not app.exception
    assert app.selectbox(key="design_week").value == "2026-W49"  # most recent first
    [frame] = app.get("iframe")
    html = base64.b64decode(frame.proto.src.removeprefix("data:text/html;base64,")).decode()
    assert 'data-ui-key="copertina"' in html
    assert 'const REPORT_WEEK = "2026-W49";' in html and html.count("<script") == 1
    assert not app.get("download_button")
    app.button(key="design-pdf").click().run()
    assert not app.exception and not app.error
    [download] = app.get("download_button")
    assert download.proto.label == "Scarica il PDF di prova"
    # "Ricarica anteprima" drops it: it may show the data before the reload.
    app.button(key="design-reload").click().run()
    assert not app.exception and not app.get("download_button")
    # A regenerated digest (new HTML) drops it too.
    app.button(key="design-pdf").click().run()
    assert app.get("download_button")
    with factory.begin() as session:
        digest = session.scalar(select(Digest).where(Digest.week == "2026-W49"))
        digest.event_slugs = ["evento-sparito"]
        digest.updated_at = digest.updated_at + timedelta(minutes=1)
    with factory.begin() as session:
        session.add(
            Event(
                slug="evento-sparito",
                title="Evento nuovo",
                first_week="2026-W49",
                last_week="2026-W49",
            )
        )
    app.run()
    assert not app.exception and not app.get("download_button")
    preview = app.get("iframe")[0].proto.src.removeprefix("data:text/html;base64,")
    assert "Evento nuovo" in base64.b64decode(preview).decode()
    # Another week: the PDF of the previous one is not offered.
    app.button(key="design-pdf").click().run()
    assert app.get("download_button")
    app.selectbox(key="design_week").set_value("2026-W48").run()
    assert not app.get("download_button")

    # WeasyPrint failing: a clear message, the preview stays.
    def broken(html):
        raise OSError("libpango mancante")

    monkeypatch.setattr(knowledge_rag.report, "render_pdf", broken)
    app.button(key="design-pdf").click().run()
    assert not app.exception
    assert any("PDF non generato" in error.value for error in app.error)
    assert app.get("iframe")


TITLES = ("Primo articolo", "Secondo articolo", "Terzo articolo")


def test_radar_card_opens_the_full_text_in_the_archive(factory, cfg, monkeypatch):
    from datetime import UTC, datetime

    import knowledge_rag.config
    import knowledge_rag.db
    from knowledge_rag.models import Enrichment
    from knowledge_rag.radar import ensure_item
    from knowledge_rag.storage import save_document

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    with factory.begin() as session:
        documents = []
        for title in TITLES:
            document, _ = save_document(
                session,
                cfg,
                {
                    "source_key": "rss:" + title,
                    "source_type": "rss_article",
                    "title": title,
                    "url": "https://example.com/" + title,
                    "text": title + ": testo completo dell'articolo.",
                },
            )
            item = ensure_item(
                session,
                document,
                "article",
                f"doc:{document.id}",
                title=title,
                url=document.url,
                source_name="Feed",
                published_at=datetime.now(UTC),
            )
            session.flush()
            session.add(
                Enrichment(
                    item_id=item.id,
                    version_id=document.active_version_id,
                    summary="Riassunto",
                    novelty="announcement",
                    relevance=0.9,
                    model="m",
                    prompt_version="v",
                )
            )
            documents.append((str(document.id), str(item.id)))
    path = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path), default_timeout=15).run()
    assert not app.exception
    # Each card opens its own document, whichever is the archive's default.
    for (document_id, item_id), title in zip(documents, TITLES, strict=True):
        app.sidebar.radio[0].set_value("Radar").run()
        app.button(key=f"open-{item_id}").click().run()
        assert not app.exception
        assert app.sidebar.radio[0].value == "Archivio"
        assert app.selectbox(key="archive_document").value == document_id
        assert f"{title}: testo completo" in app.code[1].value  # [0]: the ids
    # A withdrawn document: explained first, then opened once withdrawn ones are shown.
    with factory.begin() as session:
        from knowledge_rag.models import Document

        session.get(Document, uuid.UUID(documents[0][0])).enabled = False
    app.sidebar.radio[0].set_value("Radar").run()
    app.button(key=f"open-{documents[0][1]}").click().run()
    assert any("ritirato" in info.value for info in app.info)
    assert app.selectbox(key="archive_document").value != documents[0][0]
    next(c for c in app.checkbox if "ritirati" in c.label).check().run()
    assert not app.exception
    assert app.selectbox(key="archive_document").value == documents[0][0]
    # Choosing another document drops a request that is still waiting.
    withdrawn = next(c for c in app.checkbox if "ritirati" in c.label)
    withdrawn.uncheck().run()
    app.sidebar.radio[0].set_value("Radar").run()
    app.button(key=f"open-{documents[0][1]}").click().run()
    assert any("ritirato" in info.value for info in app.info)
    box = app.selectbox(key="archive_document")
    other = next(d for d, _ in documents[1:] if d != box.value)
    box.set_value(other).run()
    assert not any("ritirato" in info.value for info in app.info)
    next(c for c in app.checkbox if "ritirati" in c.label).check().run()
    assert app.selectbox(key="archive_document").value == other
    # Leaving the Archivio drops it too: no old notice on the next visit.
    next(c for c in app.checkbox if "ritirati" in c.label).uncheck().run()
    app.sidebar.radio[0].set_value("Radar").run()
    app.button(key=f"open-{documents[0][1]}").click().run()
    assert any("ritirato" in info.value for info in app.info)
    app.sidebar.radio[0].set_value("Radar").run()
    app.sidebar.radio[0].set_value("Archivio").run()
    assert not any("ritirato" in info.value for info in app.info)


def test_text_origin_of_video_cards():
    from types import SimpleNamespace

    from knowledge_rag.ui import text_origin

    video = SimpleNamespace(kind="video", state="new")
    analysed = SimpleNamespace(version_id="v1")
    old = SimpleNamespace(version_id=None)
    assert "Whisper" in text_origin(video, analysed, ("v1", "whisper", "ready"))
    assert "automatici" in text_origin(video, analysed, ("v1", "auto", "ready"))
    assert "in attesa di nuova analisi" in text_origin(video, old, ("v1", "auto", "ready"))
    failed = SimpleNamespace(kind="video", state="error")
    assert "nuova analisi non riuscita" in text_origin(failed, old, ("v1", "auto", "ready"))
    done = SimpleNamespace(kind="video", state="enriched")
    assert text_origin(done, old, ("v1", "auto", "ready")).endswith("titolo e descrizione.")
    assert "blocked" in text_origin(video, old, (None, None, "blocked"))
    assert text_origin(SimpleNamespace(kind="article"), analysed, ("v1", None, None)) is None
    replaced = text_origin(video, analysed, ("v2", "manual", "ready"))  # Ritenta: new text
    assert "testo precedente: in attesa di nuova analisi" in replaced
    current = text_origin(done, analysed, ("v1", "manual", "ready"))
    assert current == "Testo: sottotitoli di YouTube."
