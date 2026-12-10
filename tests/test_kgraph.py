"""Knowledge graph: extraction with verified quotes, active evidence, areas and queries."""

import json
import uuid

from sqlalchemy import select

from knowledge_rag.jobs import import_data
from knowledge_rag.kgraph import (
    advice_list,
    areas,
    compute_areas,
    duplicates,
    export_tasks,
    extract_document,
    graph_settings,
    import_results,
    merge_nodes,
    node_detail,
    path,
    related,
    scope_documents,
    search,
    stats,
)
from knowledge_rag.models import Document, Enrichment, Feed, Item, KgEvidence

TEXT = (
    "Graphify trasforma una cartella in un grafo di conoscenza. "
    "Obsidian mostra le note collegate con i wikilink. "
    "Graphify può esportare il grafo come vault Obsidian con una nota per concetto. "
    "Claude Code legge il file CLAUDE.md prima di ogni sessione. "
    "Un consiglio pratico: tenete un file index.md per ogni cartella così l'agente legge solo "
    "le note che servono."
)


def answer(**overrides):
    value = {
        "entities": [
            {
                "name": "Graphify",
                "type": "strumento",
                "description": "Crea grafi",
                "area": "RAG, ricerca e grafi",
            },
            {
                "name": "Obsidian",
                "type": "strumento",
                "description": "App di note",
                "area": "Memoria, second brain e knowledge base",
            },
            {
                "name": "Claude Code",
                "type": "strumento",
                "description": "Agente di coding",
                "area": "Agenti e coding con AI",
            },
            {
                "name": "AlphaSignal",
                "type": "azienda",
                "description": "newsletter",
                "area": "Altro",
            },
            {
                "name": "Inventato",
                "type": "concetto",
                "description": "non nel testo",
                "area": "Altro",
            },
        ],
        "relations": [
            {
                "source": "Graphify",
                "predicate": "integra",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Graphify può esportare il grafo come vault Obsidian",
                "confidence": "extracted",
            },
            # Not copied verbatim: dropped.
            {
                "source": "Claude Code",
                "predicate": "usa",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Claude Code usa sempre Obsidian per tutte le note",
                "confidence": "inferred",
            },
            {
                "source": "Claude Code",
                "predicate": "boh",
                "target": "Graphify",
                "chunk": "c0",
                "quote": "Claude Code legge il file CLAUDE.md prima di ogni sessione",
                "confidence": "inferred",
            },
        ],
        "advice": [
            {
                "title": "Un index.md per cartella",
                "how": "Così l'agente apre solo le note utili.",
                "about": ["Claude Code"],
                "area": "Memoria, second brain e knowledge base",
                "chunk": "c0",
                "quote": "tenete un file index.md per ogni cartella così l'agente legge solo le note che servono",
            },
        ],
    }
    value.update(overrides)
    return json.dumps(value)


class FakeProviders:
    llm_enabled = True

    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def complete(self, system, user, max_tokens=800, purpose=None, model=None):
        self.calls += 1
        if "Dai un nome" in system:
            return '{"title": "Grafi e note", "summary": "Strumenti per collegare le note."}'
        assert "[c0]" in user
        return self.reply


def _document(factory, cfg, key="manual:grafo", title="Video sul grafo"):
    doc_id, _ = import_data(
        factory,
        cfg,
        {
            "source_key": key,
            "source_type": "manual",
            "title": title,
            "url": "https://example.com/a",
            "text": TEXT,
        },
    )
    return uuid.UUID(str(doc_id))


def test_extraction_keeps_only_verified_quotes(factory, cfg):
    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    result = extract_document(factory, providers, {}, document_id)
    assert result["relazioni"] == 2 and result["relazioni_scartate"] == 1
    assert result["consigli"] == 1
    assert result["entita_senza_citazione"] == 1  # "Inventato" is not in the text
    with factory() as session:
        found = {n["nome"] for n in search(session, "graphify obsidian")}
        assert {"Graphify", "Obsidian"} <= found
        assert not search(session, "alphasignal")  # a newsletter is not a topic
        detail = node_detail(session, "graphify")
        assert any(
            r["relazione"] == "integra" and r["con"] == "Obsidian" for r in detail["relazioni"]
        )
        # Unknown predicate becomes the generic one, inferred and labelled as such.
        assert any(r["relazione"].startswith("collegato_a") for r in detail["relazioni"])
        assert detail["fonti"][0]["citazione"]
        hop = path(session, "Obsidian", "Claude Code")
        assert hop["passaggi"] == 2  # Obsidian - Graphify - Claude Code
        advice = advice_list(session, "index")
        assert advice[0]["consiglio"] == "Un index.md per cartella"
        assert "index.md" in advice[0]["fonti"][0]["citazione"]
    # Done once: a second run does not call the model again.
    assert extract_document(factory, providers, {}, document_id)["skipped"]
    assert providers.calls == 1


def test_areas_related_and_withdrawn_documents(factory, cfg):
    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    extract_document(factory, providers, {}, document_id)
    # Low resolution: one area for this tiny graph, named by the model (3+ nodes).
    assert compute_areas(factory, providers, {"graph": {"resolution": 0.1}}) == 1
    with factory() as session:
        found = areas(session)
        assert found[0]["area"] == "Grafi e note"
        result = related(session, "come collego Obsidian a un grafo?")
        names = [t["nome"] for t in result["argomenti"]]
        assert names[0] == "Obsidian" and "Graphify" in names  # its neighbour too
        result = related(session, "far leggere a Claude Code solo le note utili")
        assert result["consigli"] and result["fonti"]
        assert stats(session)["nodi"] >= 4
    with factory.begin() as session:
        session.get(Document, document_id).enabled = False  # withdrawn from the Archivio
    with factory() as session:
        assert stats(session)["nodi"] == 0
        assert session.scalars(select(KgEvidence)).first() is not None  # kept, not counted


def test_newsletters_are_signals_not_sources(factory, cfg):
    document_id = _document(factory, cfg)
    newsletter_id = _document(factory, cfg, key="manual:newsletter", title="Newsletter")
    with factory.begin() as session:
        feed = Feed(url="https://alphasignal.ai/feed.xml", name="AlphaSignal", kind="rss")
        session.add(feed)
        session.flush()
        item = Item(
            item_key="n1",
            kind="article",
            document_id=newsletter_id,
            feed_id=feed.id,
            title="Graphify arriva a 100k stelle",
            url="https://alphasignal.ai/x",
            source_name="AlphaSignal",
        )
        session.add(item)
        session.flush()
        session.add(
            Enrichment(
                item_id=item.id,
                summary="s",
                novelty="update",
                entities=[{"name": "Graphify", "type": "product"}],
                model="m",
                prompt_version="v",
            )
        )
    with factory() as session:
        scope = {d.id for d in scope_documents(session, graph_settings({}))}
        assert document_id in scope and newsletter_id not in scope
    extract_document(factory, FakeProviders(answer()), {}, document_id)
    with factory() as session:
        detail = node_detail(session, "Graphify", {})
        assert detail["segnalazioni"][0]["titolo"] == "Graphify arriva a 100k stelle"


def test_graph_page_with_a_built_graph(factory, cfg, monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import knowledge_rag.config
    import knowledge_rag.db

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    extract_document(factory, providers, {}, document_id)
    compute_areas(factory, providers, {"graph": {"resolution": 0.1}})
    path_ = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path_), default_timeout=20).run()
    app.sidebar.radio[0].set_value("Grafo").run()
    assert not app.exception
    assert [m.value for m in app.metric][:2] == ["1", "4"]  # 1 source; 3 entities + 1 advice
    app.text_input[0].set_value("far leggere a Claude Code solo le note utili").run()
    assert not app.exception
    assert any("index.md per cartella" in m.value for m in app.markdown)
    app.selectbox[0].set_value(
        next(o for o in app.selectbox[0].options if o.startswith("Graphify"))
    ).run()
    assert not app.exception


def _alias_answer():
    """A model that read "Cloud Code" in the transcript and named the tool correctly."""
    return json.dumps(
        {
            "entities": [
                {
                    "name": "Cloud Code",
                    "type": "strumento",
                    "description": "Agente",
                    "area": "Altro",
                },
                {
                    "name": "Claude Code",
                    "type": "strumento",
                    "description": "Agente",
                    "area": "Altro",
                },
                {
                    "name": "Quadrant",
                    "type": "strumento",
                    "description": "Vettori",
                    "area": "Altro",
                },
            ],
            "relations": [
                {
                    "source": "Cloud Code",
                    "predicate": "usa",
                    "target": "Quadrant",
                    "chunk": "c0",
                    "quote": "Cloud Code legge il database Quadrant prima di rispondere",
                    "confidence": "extracted",
                }
            ],
            "advice": [],
        }
    )


def test_misheard_names_become_one_node_and_quotes_stay_verbatim(factory, cfg):
    doc_id, _ = import_data(
        factory,
        cfg,
        {
            "source_key": "manual:udito",
            "source_type": "manual",
            "title": "Sentito male",
            "url": "",
            "text": "Cloud Code legge il database Quadrant prima di rispondere.",
        },
    )
    extract_document(factory, FakeProviders(_alias_answer()), {}, uuid.UUID(str(doc_id)))
    with factory() as session:
        names = {n["nome"] for n in search(session, "code quadrant qdrant claude")}
        assert names == {"Claude Code", "Qdrant"}
        detail = node_detail(session, "Cloud Code")  # the misheard spelling finds the node too
        assert detail["nome"] == "Claude Code"
        assert detail["relazioni"][0]["con"] == "Qdrant"
        # The quote is the text as the source has it, mistakes included.
        assert "Cloud Code legge" in detail["relazioni"][0]["evidenze"][0]["citazione"]
        assert "Cloud Code" in " ".join(detail["alias"]) or detail["alias"] == []


def test_merge_duplicates_and_prune(factory, cfg):
    document_id = _document(factory, cfg)
    extract_document(factory, FakeProviders(answer()), {}, document_id)
    with factory.begin() as session:
        from knowledge_rag.models import KgNode

        session.add(
            KgNode(
                key="obsidian app",
                name="Obsidian App",
                node_type="strumento",
                description="",
                aliases=[],
            )
        )
        session.add(
            KgNode(
                key="cartella raw",
                name="Cartella RAW",
                node_type="concetto",
                description="",
                aliases=[],
            )
        )
        session.add(
            KgNode(
                key="cartella wiki",
                name="Cartella WIKI",
                node_type="concetto",
                description="",
                aliases=[],
            )
        )
    with factory() as session:
        pairs = {(d["nodo"], d["forse_uguale_a"]) for d in duplicates(session)}
        assert ("Obsidian", "Obsidian App") in pairs or ("Obsidian App", "Obsidian") in pairs
        assert not any("Cartella" in a and "Cartella" in b for a, b in pairs)  # different things
        # A part, a feature or a broader tool is not the same thing: only spellings and plurals.
        for name in ("Claude", "Obsidian Bases", "LangChain Core", "Chain"):
            session.add(
                KgNode(
                    key=name.casefold(),
                    name=name,
                    node_type="strumento",
                    description="",
                    aliases=[],
                )
            )
        session.add(
            KgNode(
                key="langchain", name="LangChain", node_type="libreria", description="", aliases=[]
            )
        )
        session.add(
            KgNode(
                key="backlink", name="Backlink", node_type="concetto", description="", aliases=[]
            )
        )
        session.add(
            KgNode(
                key="backlinks", name="Backlinks", node_type="concetto", description="", aliases=[]
            )
        )
        session.flush()
        pairs = {frozenset((d["nodo"], d["forse_uguale_a"])) for d in duplicates(session)}
        assert frozenset(("Backlink", "Backlinks")) in pairs
        assert not any(p & {"Obsidian Bases", "LangChain Core", "Chain"} for p in pairs)
        assert frozenset(("Claude", "Obsidian")) not in pairs
    with factory.begin() as session:
        assert merge_nodes(session, "Graphify", "Obsidian")["collegamenti_spostati"] >= 0
        assert "errore" in merge_nodes(session, "Nessuno", "Obsidian")
    with factory() as session:
        assert not [n for n in search(session, "graphify") if n["nome"] == "Graphify"]
        detail = node_detail(session, "Graphify")  # the old name still resolves, as an alias
        assert detail["nome"] == "Obsidian"
        assert detail["fonti"]  # the evidence of both nodes now stands on the merged one


def test_plan_export_and_import_round_trip(factory, cfg, tmp_path):
    document_id = _document(factory, cfg)
    folder = tmp_path / "graph_pro"
    assert export_tasks(factory, {}, folder, [document_id])["finestre"] == 1
    tasks = list((folder / "tasks").glob("*.json"))
    assert len(tasks) == 1
    assert "Graphify" in json.loads(tasks[0].read_text(encoding="utf-8"))["prompt"]
    assert import_results(factory, {}, folder)[0]["esito"].startswith("incompleto")
    (folder / "results").mkdir()
    (folder / "results" / tasks[0].name).write_text(
        json.dumps({"text": "```json\n" + answer() + "\n```"}), encoding="utf-8"
    )
    report = import_results(factory, {}, folder, model="claude-plan:sonnet")
    assert report[0]["relazioni"] == 2 and report[0]["relazioni_scartate"] == 1
    assert not list((folder / "tasks").glob("*.json")) and list((folder / "done").glob("*.json"))
    with factory() as session:
        assert stats(session)["consigli"] == 1
    # Already extracted: nothing to export any more.
    assert export_tasks(factory, {}, folder, [document_id])["gia_estratti"] == 1


def test_scheduler_only_queues_the_sync(factory, cfg):
    from knowledge_rag.jobs import scheduler
    from knowledge_rag.models import Job

    scheduler(factory, cfg.model_copy(update={"startup_sync": True}), once=True)
    scheduler(factory, cfg.model_copy(update={"startup_sync": True}), once=True)  # same interval
    with factory() as session:
        assert [j.kind for j in session.scalars(select(Job))] == ["sync"]
    scheduler(factory, cfg.model_copy(update={"startup_sync": False}), once=True)  # off: nothing


def test_mcp_tools_read_the_graph_and_the_documents(factory, cfg):
    import asyncio

    from knowledge_rag.mcp_server import build_server

    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    extract_document(factory, providers, {}, document_id)
    compute_areas(factory, providers, {"graph": {"resolution": 0.1}})
    server = build_server(factory, cfg, index=None)

    def call(tool, **arguments):
        found = asyncio.run(server.call_tool(tool, arguments))
        if isinstance(found, tuple):  # (content blocks, structured result)
            content, structured = found
            if structured:
                return structured.get("result", structured)
        else:
            content = found
        values = [json.loads(block.text) for block in content]
        return values[0] if len(values) == 1 and isinstance(values[0], dict) else values

    tools = {t.name for t in asyncio.run(server.list_tools())}
    assert {"search", "get_document", "graph_related", "graph_node", "graph_advice"} <= tools
    assert not {t for t in tools if "write" in t or "delete" in t or "withdraw" in t}
    assert call("graph_stats")["nodi"] == 4
    assert call("graph_node", name="Graphify")["relazioni"]
    assert call("graph_advice", text="index")[0]["consiglio"] == "Un index.md per cartella"
    assert call("graph_related", question="far leggere a Claude Code solo le note utili")[
        "consigli"
    ]
    document = call("get_document", document_id=str(document_id), max_chars=1000)
    assert document["titolo"] == "Video sul grafo" and "Graphify" in document["testo"]
    assert "errore" in call("get_document", document_id="non-un-uuid")
    assert "errore" in call("get_weekly_digest")
