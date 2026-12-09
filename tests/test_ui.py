from pathlib import Path

from streamlit.testing.v1 import AppTest

from knowledge_rag import backlog
from knowledge_rag.jobs import load_demo
from knowledge_rag.models import Digest, Notification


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
        "Configurazione",
    ):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f"UI page failed: {page}"
