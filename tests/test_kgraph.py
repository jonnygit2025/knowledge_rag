"""Knowledge graph: extraction with verified quotes, active evidence, areas and queries."""

import json
import uuid

import pytest
from sqlalchemy import select

from knowledge_rag.jobs import import_data
from knowledge_rag.kgraph import (
    AREA_JOINING_PROMPT,
    AREA_NAMING_PROMPT,
    _join_plan,
    _parsed_joins,
    _set_nodes,
    advice_answer,
    advice_list,
    area_groups,
    areas,
    build_graph,
    compute_areas,
    coverage,
    drop_demo_extractions,
    duplicates,
    estimate_build,
    export_order,
    export_tasks,
    extract_document,
    graph_payload,
    graph_settings,
    import_results,
    mention_quote,
    merge_nodes,
    name_variants,
    near_miss,
    node_detail,
    parse_output,
    path,
    pertinence,
    plan_extraction,
    query_words,
    related,
    resolve,
    scope_documents,
    search,
    stats,
    store_extraction,
    system_prompt,
    written_alias,
    written_matches,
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

    def complete(
        self, system, user, max_tokens=800, purpose=None, model=None, validate=None, thinking=None
    ):
        self.calls += 1
        if system == AREA_NAMING_PROMPT:
            return '{"title": "Grafi e note", "summary": "Strumenti per collegare le note."}'
        if system == AREA_JOINING_PROMPT:
            return '{"unisci": []}'
        assert "[c0]" in user
        return self.reply


def _document(factory, cfg, key="manual:grafo", title="Video sul grafo", text=TEXT):
    doc_id, _ = import_data(
        factory,
        cfg,
        {
            "source_key": key,
            "source_type": "manual",
            "title": title,
            "url": "https://example.com/a",
            "text": text,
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
    # Low resolution and small areas allowed: one area for this tiny graph, named by the model.
    config = {"graph": {"resolution": 0.1, "min_area_size": 3}}
    assert compute_areas(factory, providers, config) == 1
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


VOICE_TEXT = (
    "Deepgram trascrive l'audio in tempo reale. ElevenLabs genera la voce sintetica. "
    "Whisper è un'alternativa a Deepgram per la trascrizione. "
    "ElevenLabs integra Deepgram nelle sue pipeline vocali."
)


def _voice_answer():
    """Three linked nodes, apart from the four of answer(): a group too small for an area."""
    area = "Infrastruttura e inferenza"
    return json.dumps(
        {
            "entities": [
                {"name": "Deepgram", "type": "azienda", "description": "Trascrive", "area": area},
                {"name": "ElevenLabs", "type": "azienda", "description": "Voce", "area": area},
                {"name": "Whisper", "type": "modello", "description": "Trascrive", "area": area},
            ],
            "relations": [
                {
                    "source": "Whisper",
                    "predicate": "alternativa_a",
                    "target": "Deepgram",
                    "chunk": "c0",
                    "quote": "Whisper è un'alternativa a Deepgram per la trascrizione",
                    "confidence": "extracted",
                },
                {
                    "source": "ElevenLabs",
                    "predicate": "integra",
                    "target": "Deepgram",
                    "chunk": "c0",
                    "quote": "ElevenLabs integra Deepgram nelle sue pipeline vocali",
                    "confidence": "extracted",
                },
            ],
            "advice": [],
        }
    )


def _two_groups(factory, cfg):
    """A group of 4 linked nodes (Graphify, Obsidian, Claude Code, one advice) and one of 3."""
    extract_document(factory, FakeProviders(answer()), {}, _document(factory, cfg))
    voice = _document(factory, cfg, key="manual:voce", title="Video sulla voce", text=VOICE_TEXT)
    extract_document(factory, FakeProviders(_voice_answer()), {}, voice)


OCR_TEXT = (
    "PaddleOCR legge il testo delle scansioni. Marker converte i PDF in Markdown. "
    "Marker è un'alternativa a PaddleOCR per i documenti. "
    "Docling integra PaddleOCR nella sua pipeline."
)


def _ocr_answer():
    """Three more linked nodes, a third small group (after the voice one: "deepgram" sorts
    before "docling")."""
    area = "RAG, ricerca e grafi"
    return json.dumps(
        {
            "entities": [
                {"name": "PaddleOCR", "type": "strumento", "description": "OCR", "area": area},
                {"name": "Marker", "type": "strumento", "description": "PDF", "area": area},
                {"name": "Docling", "type": "strumento", "description": "Parsing", "area": area},
            ],
            "relations": [
                {
                    "source": "Marker",
                    "predicate": "alternativa_a",
                    "target": "PaddleOCR",
                    "chunk": "c0",
                    "quote": "Marker è un'alternativa a PaddleOCR per i documenti",
                    "confidence": "extracted",
                },
                {
                    "source": "Docling",
                    "predicate": "integra",
                    "target": "PaddleOCR",
                    "chunk": "c0",
                    "quote": "Docling integra PaddleOCR nella sua pipeline",
                    "confidence": "extracted",
                },
            ],
            "advice": [],
        }
    )


def _three_groups(factory, cfg):
    """Groups of 4 (graph and notes), 3 (voice) and 3 (OCR) nodes, named in this order."""
    _two_groups(factory, cfg)
    ocr = _document(factory, cfg, key="manual:ocr", title="Video sull'OCR", text=OCR_TEXT)
    extract_document(factory, FakeProviders(_ocr_answer()), {}, ocr)


AGENT_TEXT = (
    "LangGraph è parte di LangChain. LangSmith traccia LangGraph in produzione. "
    "CrewAI è un'alternativa a LangGraph per i team di agenti. "
    "AutoGen è un'alternativa a CrewAI. LlamaIndex integra LangChain nei suoi connettori. "
    "Haystack è un'alternativa a LlamaIndex per la ricerca."
)


def _agent_answer():
    """Seven linked nodes (a tree of six links): the largest group, so the size cap is 7."""
    links = [
        ("LangGraph", "parte_di", "LangChain", "LangGraph è parte di LangChain"),
        ("LangSmith", "integra", "LangGraph", "LangSmith traccia LangGraph in produzione"),
        ("CrewAI", "alternativa_a", "LangGraph", "CrewAI è un'alternativa a LangGraph"),
        ("AutoGen", "alternativa_a", "CrewAI", "AutoGen è un'alternativa a CrewAI"),
        ("LlamaIndex", "integra", "LangChain", "LlamaIndex integra LangChain"),
        ("Haystack", "alternativa_a", "LlamaIndex", "Haystack è un'alternativa a LlamaIndex"),
    ]
    names = sorted({name for link in links for name in (link[0], link[2])})
    return json.dumps(
        {
            "entities": [
                {"name": n, "type": "libreria", "description": "Agenti", "area": "Altro"}
                for n in names
            ],
            "relations": [
                {
                    "source": source,
                    "predicate": predicate,
                    "target": target,
                    "chunk": "c0",
                    "quote": quote,
                    "confidence": "extracted",
                }
                for source, predicate, target, quote in links
            ],
            "advice": [],
        }
    )


def _four_groups(factory, cfg):
    """Groups of 7 (agent libraries), 4 (graph and notes), 3 (voice) and 3 (OCR) nodes,
    named in this order (numbers 1-4 of the phase 2 list when all are named)."""
    _three_groups(factory, cfg)
    agents = _document(factory, cfg, key="manual:agenti", title="Agenti", text=AGENT_TEXT)
    extract_document(factory, FakeProviders(_agent_answer()), {}, agents)


def _named(title, summary=None):
    return json.dumps({"title": title, "summary": summary or f"Riassunto di {title}."})


NAMES = (
    _named("Framework per agenti"),
    _named("Grafi e note"),
    _named("Voce e trascrizione", "Voce sintetica."),
    _named("OCR e PDF", "Strumenti OCR."),
)


class AreaNamer:
    """Fake model for the areas: phase 1 replies in order (one per group), the phase 2 reply
    (`joins`); keeps the prompts of both phases and the model and thinking of each call."""

    llm_enabled = True

    def __init__(self, *names, joins='{"unisci": []}'):
        self.names, self.joins = list(names), joins
        self.prompts, self.compared = [], []
        self.options = {"naming": [], "joining": []}

    @property
    def calls(self):
        return len(self.prompts) + len(self.compared)

    def complete(
        self, system, user, max_tokens=800, purpose=None, model=None, validate=None, thinking=None
    ):
        assert purpose == "graph"
        phase = "joining" if system == AREA_JOINING_PROMPT else "naming"
        self.options[phase].append({"model": model, "thinking": thinking})
        if system == AREA_JOINING_PROMPT:
            self.compared.append((user, max_tokens))
            return self.joins
        assert system == AREA_NAMING_PROMPT
        self.prompts.append(user)
        return self.names[len(self.prompts) - 1]


SMALL_AREAS = {"graph": {"resolution": 0.1, "min_area_size": 3}}


def _found(factory):
    with factory() as session:
        return [(a["area"], a["nodi"]) for a in areas(session)]


def test_phase_two_joins_the_groups_on_the_same_theme(factory, cfg):
    _four_groups(factory, cfg)
    namer = AreaNamer(*NAMES, joins='Ecco: {"unisci": [[3, 4]]}')
    assert compute_areas(factory, namer, SMALL_AREAS) == 3
    # N + 1 calls: each group named on its own, then one comparison of all of them.
    assert len(namer.prompts) == 4 and len(namer.compared) == 1 and namer.calls == 5
    assert all(p.startswith("Nodi del gruppo:\n") for p in namer.prompts)
    assert not any("Framework" in p or "Grafi" in p for p in namer.prompts)
    compared, max_tokens = namer.compared[0]
    assert max_tokens >= 1000
    lines = compared.splitlines()
    assert lines[0] == "Gruppi:" and len(lines) == 5
    # Title, size and the 8 most linked nodes (here all 7, by weighted degree then name).
    assert lines[1] == (
        '1. "Framework per agenti" (7 nodi). Nodi principali: LangGraph, CrewAI, LangChain, '
        "LlamaIndex, AutoGen, Haystack, LangSmith"
    )
    assert lines[3].startswith('3. "Voce e trascrizione" (3 nodi). Nodi principali: Deepgram')
    assert lines[4].startswith('4. "OCR e PDF" (3 nodi). Nodi principali: PaddleOCR')
    with factory() as session:
        found = areas(session)
        # 3 + 3 nodes (within the cap of 7): one area, second by size, title and summary of
        # its first group (the largest; equal sizes: the first in the list).
        assert [(a["area"], a["nodi"]) for a in found] == [
            ("Framework per agenti", 7),
            ("Voce e trascrizione", 6),
            ("Grafi e note", 4),
        ]
        assert found[1]["descrizione"] == "Voce sintetica."
        assert {"Deepgram", "PaddleOCR"} <= set(found[1]["principali"])
        assert stats(session)["aree_trovate"] == 3
        for name in ("Deepgram", "Docling"):
            assert node_detail(session, name)["area_trovata"] == "Voce e trascrizione"
        assert node_detail(session, "Deepgram")["area"] == "Infrastruttura e inferenza"
        payload = graph_payload(session)
        colours = {n["label"]: n["color"] for n in payload["nodes"]}
        assert colours["Deepgram"] == colours["Marker"] != colours["Graphify"]
        assert [title for title, _, _ in payload["legend"]] == [a["area"] for a in found]


def test_the_size_cap_keeps_large_groups_apart(factory, cfg):
    _four_groups(factory, cfg)
    # 7 + 4 nodes would exceed the largest group (7): nothing joined.
    namer = AreaNamer(*NAMES, joins='{"unisci": [[1, 2]]}')
    assert compute_areas(factory, namer, SMALL_AREAS) == 4
    assert _found(factory) == [
        ("Framework per agenti", 7),
        ("Grafi e note", 4),
        ("Voce e trascrizione", 3),
        ("OCR e PDF", 3),
    ]
    # Largest first, each one only if it fits: 4 + 3 (voice, first of the two of 3) = 7;
    # the OCR group would make 10 and stays an area of its own.
    namer = AreaNamer(*NAMES, joins='{"unisci": [[4, 3, 2]]}')
    assert compute_areas(factory, namer, SMALL_AREAS) == 3
    assert _found(factory) == [
        ("Framework per agenti", 7),  # same size: the original order
        ("Grafi e note", 7),
        ("OCR e PDF", 3),
    ]
    with factory() as session:
        assert node_detail(session, "Whisper")["area_trovata"] == "Grafi e note"


def test_join_plan_cap_and_numbers():
    # named[k - 1] is the group of number k; sizes of every group (also those not named).
    named, sizes = [0, 2, 3, 5], [10, 9, 6, 5, 8, 4]
    # Largest first; 6 does not fit (16), 5 does (15), 4 does not (19).
    assert _join_plan([[4, 1, 3, 2]], named, sizes, 15) == [[0, 3]]
    # Not integers, out of range, repeated: ignored; a set of one group joins nothing.
    assert _join_plan([[2, 2, 0, 5, -1, "3", True, 3.0]], named, sizes, 99) == []
    # A group belongs to the first set that names it, even when that set joins nothing.
    assert _join_plan([[2], [2, 3, 4], [1]], named, sizes, 99) == [[3, 5]]
    assert _join_plan([], named, sizes, 99) == []


def test_phase_two_ignores_wrong_repeated_and_taken_numbers(factory, cfg):
    _four_groups(factory, cfg)
    joins = '{"unisci": [[3, 3, 99, 0, "4", true, 4.0], "boh", [4, 3, 2], [4, 1]]}'
    namer = AreaNamer(*NAMES, joins=joins)
    assert compute_areas(factory, namer, SMALL_AREAS) == 3
    # Set 1: only the voice group (3) is valid, it joins nothing but stays in set 1. Set 2:
    # graph (2) + OCR (4) = 7. Set 3: the OCR group is taken, 1 alone joins nothing.
    assert _found(factory) == [
        ("Framework per agenti", 7),
        ("Grafi e note", 7),
        ("Voce e trascrizione", 3),
    ]
    with factory() as session:
        assert node_detail(session, "Marker")["area_trovata"] == "Grafi e note"


@pytest.mark.parametrize(
    "joins",
    ["non è JSON", '{"unisci": [[3, 4]]', '{"unisci": "3, 4"}', '{"altro": [[3, 4]]}', ""],
)
def test_invalid_phase_two_answer_joins_nothing(factory, cfg, joins):
    _four_groups(factory, cfg)
    namer = AreaNamer(*NAMES, joins=joins)
    assert compute_areas(factory, namer, SMALL_AREAS) == 4
    assert namer.calls == 5
    assert [size for _, size in _found(factory)] == [7, 4, 3, 3]


# How claude-sonnet-5-5 answers phase 2: an explanation, then the JSON in a ```json block.
EXPLAINED_JOINS = (
    "Confronto i gruppi uno per uno.\n\n"
    "- I gruppi 3 e 4 parlano entrambi di strumenti OCR per documenti: sono doppi.\n"
    "- Gemini (5) e Claude (6) sono modelli di aziende diverse: non li unisco.\n\n"
    "```json\n"
    '{"unisci": [{"tema": "strumenti OCR per documenti", "gruppi": [3, 4]}]}\n'
    "```\n\n"
    "Nessun'altra coppia: nel dubbio ho lasciato i gruppi separati."
)


def test_phase_two_answer_new_old_and_mixed_format():
    new = {"unisci": [{"tema": "OCR", "gruppi": [3, 4]}, {"tema": "VLM", "gruppi": [1, 2, 5]}]}
    assert _parsed_joins(json.dumps(new)) == [[3, 4], [1, 2, 5]]
    assert _parsed_joins('{"unisci": [[3, 17], [8, 21, 30]]}') == [[3, 17], [8, 21, 30]]
    assert _parsed_joins('{"unisci": []}') == []
    # Items of both formats; the others are skipped (numbers are checked by _join_plan).
    mixed = [
        {"tema": "OCR", "gruppi": [3, 4]},
        [5, 6],
        {"tema": "senza gruppi"},
        {"tema": "gruppi come testo", "gruppi": "7, 8"},
        {"gruppi": [9, "10"]},  # without a theme it is still a set
        "boh",
        7,
        None,
        [],
    ]
    assert _parsed_joins(json.dumps({"unisci": mixed})) == [[3, 4], [5, 6], [9, "10"], []]


def test_phase_two_answer_with_text_around_the_json():
    from knowledge_rag.enrichment import _first_json_object

    # The shared parser finds the object after the explanation and stops at its end.
    expected = {"unisci": [{"tema": "strumenti OCR per documenti", "gruppi": [3, 4]}]}
    assert json.loads(_first_json_object(EXPLAINED_JOINS)) == expected
    assert _parsed_joins(EXPLAINED_JOINS) == [[3, 4]]
    after = '```json\n{"unisci": [[3, 4]]}\n```\nScarto {5, 6}: aziende diverse.'
    assert _parsed_joins(after) == [[3, 4]]
    # Braces that are no JSON and objects without "unisci" before it: the first one with it.
    braces = (
        'Coppie candidate {3, 4} e {5, 6}; il formato è {"tema": "...", "gruppi": [...]}, per '
        'esempio {"tema": "OCR", "gruppi": [1, 2]}.\n```json\n{"unisci": [[3, 4]]}\n```\n'
        '{"unisci": [[5, 6]]}'
    )
    assert _parsed_joins(braces) == [[3, 4]]


@pytest.mark.parametrize(
    "text",
    [
        '{"tema": "OCR", "gruppi": [3, 4]}',
        'Testo {senza} JSON {"unisci": ',
        '```json\n{"unisci": {"tema": "OCR", "gruppi": [3, 4]}}\n```',
        None,
    ],
)
def test_phase_two_answer_without_the_list_is_not_valid(text):
    from knowledge_rag.enrichment import EnrichmentError

    with pytest.raises(EnrichmentError):
        _parsed_joins(text)


def test_phase_two_model_thinking_and_room(factory, cfg):
    """Phase 2 asks graph.area_join_model (default graph.model; None = LLM_MODEL) with no
    thinking field and 4000 tokens; phase 1 keeps graph.model and ANTHROPIC_THINKING."""
    _four_groups(factory, cfg)
    cases = [
        ({}, None),
        ({"model": "modello-grafo"}, "modello-grafo"),
        ({"model": "modello-grafo", "area_join_model": "claude-sonnet-5-5"}, "claude-sonnet-5-5"),
        ({"area_join_model": "claude-sonnet-5-5"}, "claude-sonnet-5-5"),
    ]
    for settings, model in cases:
        namer = AreaNamer(*NAMES, joins=EXPLAINED_JOINS)
        assert compute_areas(factory, namer, {"graph": {**SMALL_AREAS["graph"], **settings}}) == 3
        assert namer.options["joining"] == [{"model": model, "thinking": ""}]
        assert namer.compared[0][1] == 4000
        assert namer.options["naming"] == [{"model": settings.get("model"), "thinking": None}] * 4
        assert _found(factory)[1] == ("Voce e trascrizione", 6)


def test_phase_two_on_anthropic_sends_no_thinking(factory, cfg):
    """With ANTHROPIC_THINKING=disabled phase 1 sends it; the phase 2 request, on
    graph.area_join_model, has no thinking field, and its explained answer joins the groups."""
    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.providers import Providers

    _four_groups(factory, cfg)
    requests, names = [], iter(NAMES)

    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        if body["system"] == AREA_JOINING_PROMPT:
            return _anthropic_reply(EXPLAINED_JOINS)
        return _anthropic_reply(next(names))

    cfg = anthropic_cfg(cfg, anthropic_thinking="disabled")
    config = {"graph": {**SMALL_AREAS["graph"], "area_join_model": "claude-sonnet-5-5"}}
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert compute_areas(factory, Providers(cfg, factory, client=client), config) == 3
    *naming, joining = requests
    assert len(naming) == 4
    for body in naming:
        assert body["model"] == "claude-haiku-5-5" and body["thinking"] == {"type": "disabled"}
    assert joining["system"] == AREA_JOINING_PROMPT and "thinking" not in joining
    assert joining["model"] == "claude-sonnet-5-5" and joining["max_tokens"] == 4000
    assert _found(factory)[1] == ("Voce e trascrizione", 6)


def test_group_with_an_invalid_name_keeps_the_fallback_and_is_not_compared(factory, cfg):
    _four_groups(factory, cfg)
    namer = AreaNamer(NAMES[0], "non è JSON", *NAMES[2:], joins='{"unisci": [[2, 3]]}')
    assert compute_areas(factory, namer, SMALL_AREAS) == 3
    # Only the groups named by the model are listed: number 2 is now the voice group.
    lines = namer.compared[0][0].splitlines()
    assert len(lines) == 4 and lines[2].startswith('2. "Voce e trascrizione"')
    assert "Graphify" not in namer.compared[0][0]
    assert _found(factory) == [
        ("Framework per agenti", 7),
        ("Voce e trascrizione", 6),
        ("Claude Code · Graphify · Obsidian", 4),  # fallback: its 3 most linked nodes
    ]


def test_failed_area_phases_log_the_error_type_only(factory, cfg, caplog):
    """A failed name (phase 1) or comparison (phase 2) still never blocks the areas, but
    leaves a warning with the type of the error: never the answer nor the error text."""
    import logging

    from knowledge_rag.providers import ProviderHTTPError

    _four_groups(factory, cfg)

    class Failing(AreaNamer):
        def complete(self, system, user, **kwargs):
            if system == AREA_NAMING_PROMPT and len(self.prompts) == 1:
                self.prompts.append(user)
                raise ProviderHTTPError(400, "Provider HTTP 400: testo-della-risposta")
            return super().complete(system, user, **kwargs)

    namer = Failing(*NAMES, joins="risposta-non-valida")
    with caplog.at_level(logging.WARNING, logger="knowledge_rag.kgraph"):
        assert compute_areas(factory, namer, SMALL_AREAS) == 4
    warnings = [r for r in caplog.records if r.name == "knowledge_rag.kgraph"]
    assert [r.levelno for r in warnings] == [logging.WARNING] * 2
    first, second = (r.getMessage() for r in warnings)
    assert "fase 1" in first and "ProviderHTTPError" in first
    assert "fase 2" in second and "EnrichmentError" in second
    assert "testo-della-risposta" not in caplog.text
    assert "risposta-non-valida" not in caplog.text
    assert _found(factory)[1] == ("Claude Code · Graphify · Obsidian", 4)  # the fallback


def test_titles_still_equal_are_made_distinct(factory, cfg):
    _four_groups(factory, cfg)
    # Same title for two groups (case, spaces and punctuation do not count), no join asked.
    namer = AreaNamer(*NAMES[:3], _named("  VOCE e trascrizione! "))
    assert compute_areas(factory, namer, SMALL_AREAS) == 4
    assert _found(factory) == [
        ("Framework per agenti", 7),
        ("Grafi e note", 4),
        ("Voce e trascrizione", 3),
        ("VOCE e trascrizione! · PaddleOCR", 3),  # + its most linked node
    ]
    with factory() as session:
        assert node_detail(session, "Marker")["area_trovata"] == (
            "VOCE e trascrizione! · PaddleOCR"
        )


def test_node_updates_cover_every_batch(factory):
    from collections import Counter

    from knowledge_rag.models import KgNode

    with factory.begin() as session:
        session.add_all(
            KgNode(key=f"nodo {i}", name=f"Nodo {i}", node_type="concetto") for i in range(1201)
        )
    with factory.begin() as session:
        ids = list(session.scalars(select(KgNode.id).order_by(KgNode.key)))
        _set_nodes(session, ids[:1001], area="Altro")  # batches of 500, 500 and 1
    with factory() as session:
        assert Counter(session.scalars(select(KgNode.area))) == {"Altro": 1001, None: 200}
    with factory.begin() as session:
        _set_nodes(session, None, area="Ricerca e paper")  # every node
    with factory() as session:
        assert set(session.scalars(select(KgNode.area))) == {"Ricerca e paper"}


def _graph_tables_free(factory):
    """PostgreSQL: whether a migration could take the graph tables now (NOWAIT); always true
    elsewhere."""
    from sqlalchemy import text

    if factory.kw["bind"].dialect.name != "postgresql":
        return True
    try:
        with factory.begin() as session:
            session.execute(
                text(
                    "LOCK TABLE kg_nodes, kg_edges, kg_evidence, kg_extractions, kg_communities, "
                    "documents IN ACCESS EXCLUSIVE MODE NOWAIT"
                )
            )
    except Exception:
        return False
    return True


def test_areas_call_the_model_with_no_transaction_open(factory, cfg):
    """The graph is read in a session closed before the model calls, the areas are written
    after them in one short transaction: during the calls no session of the factory is in a
    transaction, the previous areas stay readable and intact, and (PostgreSQL) a migration
    could lock the graph tables. The areas are the same as always."""
    from sqlalchemy import event

    _four_groups(factory, cfg)
    assert compute_areas(factory, AreaNamer(*NAMES), SMALL_AREAS) == 4
    before = _found(factory)
    in_transaction, seen = set(), []

    @event.listens_for(factory, "after_begin")
    def began(session, transaction, connection):
        in_transaction.add(session)

    @event.listens_for(factory, "after_transaction_end")
    def ended(session, transaction):
        if transaction.parent is None:
            in_transaction.discard(session)

    class Watching(AreaNamer):
        def complete(self, system, user, **kwargs):
            # An exception here would count as a failed call: record now, check after.
            seen.append(
                (len(in_transaction), _found(factory) == before, _graph_tables_free(factory))
            )
            return super().complete(system, user, **kwargs)

    namer = Watching(*NAMES, joins='{"unisci": [[3, 4]]}')
    assert compute_areas(factory, namer, SMALL_AREAS) == 3
    assert seen == [(0, True, True)] * 5  # 4 names, 1 comparison
    assert _found(factory) == [
        ("Framework per agenti", 7),
        ("Voce e trascrizione", 6),
        ("Grafi e note", 4),
    ]
    with factory() as session:
        assert node_detail(session, "Deepgram")["area"] == "Infrastruttura e inferenza"
        assert node_detail(session, "Docling")["area_trovata"] == "Voce e trascrizione"


def test_areas_without_the_model_are_never_joined(factory, cfg):
    _three_groups(factory, cfg)
    disabled = AreaNamer(joins='{"unisci": [[2, 3]]}')
    disabled.llm_enabled = False
    unnamed = AreaNamer(joins='{"unisci": [[2, 3]]}')
    for providers, name in ((None, True), (disabled, True), (unnamed, False)):
        assert compute_areas(factory, providers, SMALL_AREAS, name=name) == 3
        found = _found(factory)
        # Fallback titles: the 3 most linked nodes of each group.
        assert [size for _, size in found] == [4, 3, 3]
        assert found[1:] == [
            ("Deepgram · ElevenLabs · Whisper", 3),
            ("PaddleOCR · Docling · Marker", 3),
        ]
    assert disabled.calls == 0 and unnamed.calls == 0


def test_area_settings_defaults_and_wrong_values():
    spec = graph_settings({})
    assert spec["resolution"] == 1.0 and spec["min_area_size"] == 12
    assert spec["area_join_model"] is None and spec["model"] is None  # = LLM_MODEL
    spec = graph_settings({"graph": {"area_join_model": "claude-sonnet-5-5"}})
    assert spec["area_join_model"] == "claude-sonnet-5-5" and spec["model"] is None
    spec = graph_settings({"graph": {"min_area_size": 5, "resolution": 1}})
    assert spec["min_area_size"] == 5 and spec["resolution"] == 1
    for wrong in (True, "5", 5.5):  # true is no count; text and decimals are not taken
        assert graph_settings({"graph": {"min_area_size": wrong}})["min_area_size"] == 12


def test_area_groups_keep_large_groups_whatever_the_reading_order():
    import random
    from types import SimpleNamespace

    import networkx as nx

    karate = nx.karate_club_graph()  # 34 linked nodes, weighted
    nodes = {n: SimpleNamespace(key=f"nodo {n:02d}", name=f"Nodo {n}") for n in karate}

    def read(order_seed):
        """The same graph read in another order, like rows from the database."""
        rng = random.Random(order_seed)
        graph = nx.Graph()
        shuffled = list(karate)
        rng.shuffle(shuffled)
        for n in shuffled + ["solo"]:  # plus one node without links
            graph.add_node(n, node=nodes.get(n) or SimpleNamespace(key="solo", name="Solo"))
        edges = list(karate.edges(data="weight"))
        rng.shuffle(edges)
        for u, v, weight in edges:
            graph.add_edge(*((u, v) if rng.random() < 0.5 else (v, u)), weight=weight)
        return graph

    spec = graph_settings({"graph": {"resolution": 1.0, "min_area_size": 1}})
    every = area_groups(read(0), spec)
    assert sum(len(g) for g in every) == 34  # every linked node, never the one without links
    assert [len(g) for g in every] == sorted((len(g) for g in every), reverse=True)
    for order_seed in range(1, 6):
        assert area_groups(read(order_seed), spec) == every
    smallest = min(len(g) for g in every)
    largest = max(len(g) for g in every)
    assert smallest < largest  # the karate club splits in groups of different sizes
    spec = {**spec, "min_area_size": smallest + 1}
    assert area_groups(read(3), spec) == [g for g in every if len(g) > smallest]


def test_small_groups_are_no_area_and_are_not_named(factory, cfg):
    _two_groups(factory, cfg)
    namer = FakeProviders(answer())
    # The group of 3 would be named (3+ nodes) but is below min_area_size: no area, no call.
    assert compute_areas(factory, namer, {"graph": {"resolution": 0.1, "min_area_size": 4}}) == 1
    assert namer.calls == 1
    with factory() as session:
        assert [(a["area"], a["nodi"]) for a in areas(session)] == [("Grafi e note", 4)]
        assert stats(session)["aree_trovate"] == 1
        assert node_detail(session, "Graphify")["area_trovata"] == "Grafi e note"
        voice = node_detail(session, "Deepgram")
        assert voice["area_trovata"] is None and voice["relazioni"]
        assert voice["area"] == "Infrastruttura e inferenza"  # the declared area stays
        assert search(session, "deepgram")[0]["area_trovata"] is None
        assert related(session, "Deepgram e Whisper")["argomenti"][0]["area_trovata"] is None
        payload = graph_payload(session)
        by_label = {n["label"]: n for n in payload["nodes"]}
        assert by_label["Deepgram"]["color"] == "#bab0ac"  # grey: no area
        assert "Area trovata" not in by_label["Deepgram"]["title"]
        assert by_label["Graphify"]["color"] != "#bab0ac"
        assert [title for title, _, _ in payload["legend"]] == ["Grafi e note"]
        only = graph_payload(session, area_titles=["Grafi e note"])
        assert "Deepgram" not in {n["label"] for n in only["nodes"]}
    # Allowed down to 3 nodes: two areas, both named (two themes, two titles), then compared.
    namer = AreaNamer(_named("Grafi e note"), _named("Voce e trascrizione"))
    assert compute_areas(factory, namer, {"graph": {"resolution": 0.1, "min_area_size": 3}}) == 2
    assert len(namer.prompts) == 2 and len(namer.compared) == 1
    with factory() as session:
        assert [a["area"] for a in areas(session)] == ["Grafi e note", "Voce e trascrizione"]
    # Defaults (12 nodes at least): no area for these small groups, no call to the model.
    namer = FakeProviders(answer())
    assert compute_areas(factory, namer, {}) == 0 and namer.calls == 0
    with factory() as session:
        assert areas(session) == [] and stats(session)["aree_trovate"] == 0
        assert node_detail(session, "Graphify")["area_trovata"] is None
        assert graph_payload(session)["legend"] == []


def test_cli_graph_commands_with_nodes_without_area(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    from knowledge_rag import cli

    _two_groups(factory, cfg)
    compute_areas(factory, None, {"graph": {"resolution": 0.1, "min_area_size": 4}})
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    runner = CliRunner()

    def run(*args):
        result = runner.invoke(cli.app, ["graph", *args])
        assert result.exit_code == 0, result.output
        return json.loads(result.output)

    found = run("aree")
    assert len(found) == 1 and found[0]["nodi"] == 4  # not named: the 3 main nodes
    assert set(found[0]["area"].split(" · ")) <= {"Graphify", "Obsidian", "Claude Code"}
    state = run("stato")
    assert state["aree_trovate"] == 1 and state["nodi"] == 7  # 4 + 3, the 3 without area
    node = run("nodo", "Deepgram")
    assert node["nome"] == "Deepgram" and node["area_trovata"] is None
    assert run("nodo", "Graphify")["area_trovata"] == found[0]["area"]
    assert run("area", "Deepgram") == {"errore": "area non trovata: Deepgram"}
    assert run("area", "Graphify")["argomenti"]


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


@pytest.mark.parametrize(
    ("smallest", "area"),
    [(3, "Grafi e note"), (None, None)],  # None: default min_area_size, 4 nodes are no area
)
def test_graph_page_with_a_built_graph(factory, cfg, monkeypatch, smallest, area):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import knowledge_rag.config
    import knowledge_rag.db

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    extract_document(factory, providers, {}, document_id)
    spec = {"resolution": 0.1, **({"min_area_size": smallest} if smallest else {})}
    assert compute_areas(factory, providers, {"graph": spec}) == (1 if area else 0)
    path_ = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path_), default_timeout=20).run()
    app.sidebar.radio[0].set_value("Grafo").run()
    assert not app.exception
    # 1 source; 3 entities + 1 advice; areas found.
    values = [m.value for m in app.metric]
    assert values[:2] == ["1", "4"] and values[4] == ("1" if area else "0")
    assert any("Nessuna area trovata" in i.value for i in app.info) is (area is None)
    assert any("senza area" in m.value for m in app.markdown)  # legend of the map
    app.text_input[0].set_value("far leggere a Claude Code solo le note utili").run()
    assert not app.exception
    assert any("index.md per cartella" in m.value for m in app.markdown)
    app.selectbox[0].set_value(
        next(o for o in app.selectbox[0].options if o.startswith("Graphify"))
    ).run()
    assert not app.exception
    assert any(f"area trovata: {area or '—'}" in c.value for c in app.caption)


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
    graph_stats = call("graph_stats")
    # 4 nodes are below the default graph.min_area_size: no area, nodes without one.
    assert graph_stats["nodi"] == 4 and graph_stats["aree_trovate"] == 0
    assert call("graph_areas") == []
    assert "errore" in call("graph_area", name="Grafi")
    node = call("graph_node", name="Graphify")
    assert node["relazioni"] and node["area_trovata"] is None
    assert call("graph_related", question="graphify")["argomenti"][0]["area_trovata"] is None
    assert call("graph_advice", text="index")["consigli"][0]["consiglio"] == (
        "Un index.md per cartella"
    )
    empty = call("graph_advice", text="email design")
    assert empty["pertinente"] is False and empty["copertura"]["documenti_estratti"] == 1
    canva = call("graph_related", question="Canva")
    assert canva["pertinente"] is False and not canva["argomenti"] and not canva["consigli"]
    assert call("graph_related", question="far leggere a Claude Code solo le note utili")[
        "consigli"
    ]
    document = call("get_document", document_id=str(document_id), max_chars=1000)
    assert document["titolo"] == "Video sul grafo" and "Graphify" in document["testo"]
    assert "errore" in call("get_document", document_id="non-un-uuid")
    assert "errore" in call("get_weekly_digest")


# ------------------------------------------------------------------------------ pertinence (B-037)
def test_pertinence_whole_words_case_and_accents():
    # A word inside a longer word is not a match: "Canva" is not "Canvas".
    assert pertinence("Canva", ["Obsidian Canvas"]) == 0
    assert pertinence("canvas", ["Obsidian Canvas"]) >= 0.9
    # A name whole in the question, whatever the case.
    assert pertinence("come dare memoria a claude code", ["Claude Code"]) == 1
    assert pertinence("CLAUDE CODE", ["Claude Code"]) == 1
    # "Claude Code" above "Claude App", which shares one word of two.
    assert 0.5 < pertinence("claude code", ["Claude App"]) < 1
    assert pertinence("claude code", ["Claude App"]) < pertinence("claude code", ["Claude Code"])
    # A name that is a stop word or a short word still counts when it is whole in the question.
    assert pertinence("AI", ["AI"]) == 1
    assert pertinence("AI", ["AI istituzionale"]) >= 0.9  # a short word picks names...
    assert pertinence("AI", ["Nota"], description="pensa ai clienti") == 0  # ...not text
    assert pertinence("automazioni con Make", ["Make"]) == 1
    assert "make" in query_words("automazioni con Make")
    assert pertinence("make", ["Makefile"]) == 0
    assert near_miss("Canva", ["Obsidian Canvas"])
    assert not near_miss("design di un'app mobile", ["Curva di apprendimento"])
    # A generic word ("app") is never the only anchor; it counts half next to specific words.
    assert pertinence("design di un'app mobile", ["Claude App"]) == 0
    question = "design di un'app mobile"
    assert pertinence(question, ["Claude App"], description="L'app mobile di Claude") < 0.5
    assert pertinence("figma app", ["Figma App"]) == 1
    assert pertinence("figma", ["Figma App"]) >= 0.9
    # Accents and case do not count.
    assert pertinence("citta", ["Città intelligenti"]) >= 0.9
    assert pertinence("Città intelligenti", ["citta intelligenti"]) == 1
    assert pertinence("CAFFÈ", [], description="un caffe al giorno") > 0.5
    # Only the description or the quotes: the share of the words found counts.
    assert pertinence("pdf", ["Report"], description="esporta il PDF") >= 0.5
    assert pertinence("email design", ["Report"], description="un design pulito") < 0.5
    assert pertinence("email design", ["Report"], quotes=["design delle email"]) == 0.8
    # Advice titles are sentences: text, not names.
    assert pertinence("cartella", ["Un index.md per cartella"], advice=True) == 0.8
    assert pertinence("email", ["Un index.md per cartella"], advice=True) == 0
    assert query_words("Come posso usare il PDF?") == ["pdf"]


def _small_graph(factory, cfg):
    document_id = _document(factory, cfg)
    providers = FakeProviders(answer())
    extract_document(factory, providers, {}, document_id)
    compute_areas(factory, providers, {"graph": {"resolution": 0.1}})


def test_search_answers_only_when_pertinent(factory, cfg):
    _small_graph(factory, cfg)
    with factory() as session:
        assert not search(session, "Canva")
        assert [n["nome"] for n in search(session, "claude code")][0] == "Claude Code"
        found = {n["nome"] for n in search(session, "graphify obsidian")}  # one word each
        assert {"Graphify", "Obsidian"} <= found
        assert resolve(session, "Canva") is None  # no partial match inside a word
        assert resolve(session, "code").name == "Claude Code"  # a whole word still is

        result = related(session, "Canva")
        assert result["pertinente"] is False
        assert result["messaggio"] == "Nulla nel grafo su questo argomento."
        assert not result["argomenti"] and not result["consigli"] and not result["fonti"]
        covered = result["copertura"]
        assert covered["documenti_estratti"] == 1 and covered["per_tipo_fonte"] == {"manual": 1}
        assert covered["documenti_fonti_ufficiali"] == 1

        # Semantic passages never make an answer by themselves.
        chunks = list(session.scalars(select(KgEvidence.chunk_id)))
        assert related(session, "email design", chunks)["pertinente"] is False

        result = related(session, "OBSIDIAN")
        assert result["pertinente"] is True
        first = result["argomenti"][0]
        assert first["nome"] == "Obsidian" and first["corrispondenza"] == "diretta"

        # Aliases from config.yaml (and data/graph_aliases.yaml) still find the node.
        config = {"graph": {"aliases": {"Obsidian": ["Ossidiana"]}}}
        assert related(session, "ossidiana", config=config)["argomenti"][0]["nome"] == "Obsidian"
        assert related(session, "ossidiana")["pertinente"] is False
        # The threshold is configurable.
        strict = {"graph": {"min_score": 1}}
        assert not advice_list(session, "cartella", config=strict)
        assert advice_list(session, "cartella")

        empty = advice_answer(session, "email design")
        assert empty["pertinente"] is False and empty["consigli"] == []
        assert empty["copertura"]["documenti_estratti"] == 1
        assert advice_answer(session, "index")["consigli"][0]["consiglio"] == (
            "Un index.md per cartella"
        )


def test_cli_search_and_advice_say_when_nothing_is_pertinent(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    from knowledge_rag import cli

    _small_graph(factory, cfg)
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    monkeypatch.setattr(cli, "services", lambda: (cfg, factory, None))  # no vector index
    runner = CliRunner()
    result = runner.invoke(cli.app, ["graph", "cerca", "Canva"])
    assert result.exit_code == 0, result.output
    reply = json.loads(result.output)
    assert reply["pertinente"] is False and reply["copertura"]["documenti_estratti"] == 1
    reply = json.loads(runner.invoke(cli.app, ["graph", "cerca", "claude code"]).output)
    assert reply["pertinente"] is True and reply["argomenti"][0]["nome"] == "Claude Code"
    reply = json.loads(runner.invoke(cli.app, ["graph", "consigli", "--testo", "PDF"]).output)
    assert reply["pertinente"] is False and reply["consigli"] == []
    reply = json.loads(runner.invoke(cli.app, ["graph", "consigli", "--testo", "index"]).output)
    assert reply["consigli"][0]["consiglio"] == "Un index.md per cartella"


def test_graph_page_says_when_nothing_is_pertinent(factory, cfg, monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import knowledge_rag.config
    import knowledge_rag.db

    monkeypatch.setattr(knowledge_rag.config, "settings", lambda: cfg)
    monkeypatch.setattr(knowledge_rag.db, "session_factory", lambda: factory)
    _small_graph(factory, cfg)
    path_ = Path(__file__).resolve().parents[1] / "src/knowledge_rag/ui.py"
    app = AppTest.from_file(str(path_), default_timeout=20).run()
    app.sidebar.radio[0].set_value("Grafo").run()
    app.text_input[0].set_value("Canva").run()
    assert not app.exception
    assert any("Nulla nel grafo su questo argomento" in m.value for m in app.info)
    assert not any("Argomenti collegati" in m.value for m in app.markdown)


def _other_graph(factory, cfg):
    """A second document with names that are stop words or generic: AI, Make, Claude App."""
    doc_id, _ = import_data(
        factory,
        cfg,
        {
            "source_key": "manual:nomi",
            "source_type": "manual",
            "title": "Nomi corti",
            "url": "",
            "text": "Make collega le app tra loro. AI generativa per tutti. "
            "Claude App gira sul telefono.",
        },
    )
    entities = [
        {"name": "Make", "type": "strumento", "description": "Automazioni", "area": "Altro"},
        {"name": "AI", "type": "concetto", "description": "Intelligenza", "area": "Altro"},
        {
            "name": "Claude App",
            "type": "strumento",
            "description": "L'app di Claude per desktop e telefono",
            "area": "Altro",
        },
    ]
    reply = json.dumps({"entities": entities, "relations": [], "advice": []})
    extract_document(factory, FakeProviders(reply), {}, uuid.UUID(str(doc_id)))


def test_stop_word_and_generic_names(factory, cfg):
    _other_graph(factory, cfg)
    with factory() as session:
        assert [a["nome"] for a in related(session, "AI")["argomenti"]] == ["AI"]
        found = related(session, "automazioni con Make")["argomenti"]
        assert found[0]["nome"] == "Make"
        assert related(session, "design di un'app mobile")["pertinente"] is False
        assert related(session, "claude app")["argomenti"][0]["nome"] == "Claude App"


def test_names_of_generic_words_only_are_never_strong_alone():
    """A name made only of generic or stop words, whole in a question that has a specific
    word, is no whole-name match: a generic word gives 0.5 (an answer at the default
    threshold, below the strong 0.75), a stop word nothing ("ai" is also the preposition)."""
    for question, name in [
        ("design di una app mobile", "App"),
        ("scrivere una code review", "Code"),
        ("quali skills servono per Obsidian", "Skills"),
        ("un tool per i PDF", "Tool"),
        ("modelli per l'OCR delle fatture", "Modelli"),
        ("agenti per il marketing", "Agenti"),
        ("claude code", "Code"),
    ]:
        assert pertinence(question, [name]) == 0.5, (question, name)
    assert pertinence("come rispondere ai clienti", ["AI"]) == 0
    assert pertinence("AI per i video", ["AI"]) == 0
    # The question has no specific word: the name is all it asks.
    assert pertinence("skills", ["Skills"]) == 1
    assert pertinence("quali sono le app", ["App"]) == 1
    assert pertinence("cos'è l'AI?", ["AI"]) == 1
    # A name with a specific word, or a specific alias, is matched as before.
    assert pertinence("Claude Code", ["Claude Code"]) == 1
    assert pertinence("memoria per Claude Code", ["Code", "Claude Code"]) == 1
    assert pertinence("design di una app mobile", ["Claude App"]) == 0
    assert pertinence("figma app", ["Figma App"]) == 1


GENERIC_FILLER = "Questa parte del video parla d'altro e serve solo a separare i passaggi. " * 3
GENERIC_TEXT = (
    "Lovable genera una App completa partendo da un prompt scritto in italiano. "
    + GENERIC_FILLER
    + "Claude Code usa le Skills per i compiti ripetuti di ogni giorno. "
    + GENERIC_FILLER
    + "Un consiglio pratico: fate disegnare la App a Lovable prima di scrivere il backend."
)


def _generic_graph(factory, cfg):
    """Nodes named by a generic word (App, Skills) linked to specific ones, and an advice."""
    document_id = _source(factory, cfg, "manual:generici", "manual", GENERIC_TEXT)
    area = "Agenti e coding con AI"
    entities = [
        {"name": "App", "type": "concetto", "description": "Applicazione", "area": area},
        {"name": "Lovable", "type": "strumento", "description": "Genera siti", "area": area},
        {"name": "Claude Code", "type": "strumento", "description": "Agente", "area": area},
        {"name": "Skills", "type": "concetto", "description": "Istruzioni", "area": area},
    ]
    relations = [
        {
            "source": "Lovable",
            "predicate": "collegato_a",
            "target": "App",
            "chunk": "c0",
            "quote": "Lovable genera una App completa partendo da un prompt",
            "confidence": "extracted",
        },
        {
            "source": "Claude Code",
            "predicate": "usa",
            "target": "Skills",
            "chunk": "c0",
            "quote": "Claude Code usa le Skills per i compiti ripetuti",
            "confidence": "extracted",
        },
    ]
    advice = [
        {
            "title": "Prototipo prima del backend",
            "how": "Fate prima le schermate e poi il codice del server.",
            "about": ["App", "Lovable"],
            "area": area,
            "chunk": "c0",
            "quote": "fate disegnare la App a Lovable prima di scrivere il backend",
        }
    ]
    reply = answer(entities=entities, relations=relations, advice=advice)
    result = extract_document(factory, FakeProviders(reply), {}, document_id)
    assert result["menzioni"] == 4 and result["relazioni"] == 2 and result["consigli"] == 1


def test_a_generic_name_does_not_drag_neighbours_and_advice(factory, cfg):
    _generic_graph(factory, cfg)
    with factory() as session:
        # "App" answers weakly: no neighbour (Lovable), no advice.
        weak = related(session, "design di una app mobile")
        assert weak["pertinente"] is True
        assert [(a["nome"], a["corrispondenza"]) for a in weak["argomenti"]] == [("App", "diretta")]
        assert weak["consigli"] == []
        # A specific name is still a strong match and brings its neighbours.
        strong = related(session, "Claude Code")
        names = [a["nome"] for a in strong["argomenti"]]
        assert names[0] == "Claude Code" and "Skills" in names
        # The question is only the generic name: its neighbours and advice come in.
        alone = related(session, "app")
        assert {"App", "Lovable"} <= {a["nome"] for a in alone["argomenti"]}
        assert [c["consiglio"] for c in alone["consigli"]] == ["Prototipo prima del backend"]


def test_weak_match_does_not_drag_neighbours(factory, cfg):
    _small_graph(factory, cfg)
    with factory() as session:
        # Two words of three only in Graphify's quote: a weak match, no neighbours, no advice.
        weak = related(session, "trasforma conoscenza zebra")
        assert weak["pertinente"] is True
        names = {a["nome"] for a in weak["argomenti"]}
        assert "Graphify" in names and "Claude Code" not in names
        assert all(a["corrispondenza"] == "diretta" for a in weak["argomenti"])
        assert not weak["consigli"]
        # A name match still brings its neighbours and their advice.
        strong = related(session, "Claude Code")
        assert {"Graphify"} <= {a["nome"] for a in strong["argomenti"]}
        assert strong["consigli"]


def test_evidence_without_node_or_edge_is_skipped(factory, cfg):
    _small_graph(factory, cfg)
    with factory.begin() as session:
        model = session.scalars(select(KgEvidence)).first()
        session.add(
            KgEvidence(
                extraction_id=model.extraction_id,
                document_id=model.document_id,
                chunk_id=model.chunk_id,
                node_id=None,
                edge_id=None,
                kind="mention",
                quote="orfana",
            )
        )
    with factory() as session:
        chunks = list(session.scalars(select(KgEvidence.chunk_id)))
        assert related(session, "Obsidian", chunks)["argomenti"][0]["nome"] == "Obsidian"


def test_advice_in_another_area(factory, cfg):
    _small_graph(factory, cfg)
    with factory() as session:
        here = advice_answer(session, "index", area="Agenti e coding")
        assert here["pertinente"] is True and here["consigli"] == []
        assert here["messaggio"].startswith("Nessun consiglio in quest'area")
        assert here["altre_aree"] == ["Memoria, second brain e knowledge base"]
        assert advice_answer(session, "index", area="Memoria")["consigli"]
        assert advice_answer(session, "email", area="Memoria")["pertinente"] is False


def _source(factory, cfg, key, source_type, text=TEXT, seen="2026-12-01"):
    from datetime import datetime

    doc_id, _ = import_data(
        factory,
        cfg,
        {"source_key": key, "source_type": source_type, "title": key, "url": "", "text": text},
    )
    with factory.begin() as session:
        session.get(Document, doc_id).first_seen_at = datetime.fromisoformat(seen)
    return uuid.UUID(str(doc_id))


def test_export_order_kinds_limit_and_size(factory, cfg, tmp_path):
    library = _source(factory, cfg, "library:libro", "library_pdf", TEXT * 6, "2026-12-10")
    old_blog = _source(factory, cfg, "rss:vecchio", "rss_article", seen="2026-11-01")
    new_blog = _source(factory, cfg, "rss:nuovo", "rss_article", seen="2026-12-05")
    page = _source(factory, cfg, "web:pagina", "web_page", seen="2026-12-09")
    video = _source(factory, cfg, "youtube:abcdefghijk", "youtube_transcript", seen="2026-10-01")
    tiny = _source(factory, cfg, "rss:breve", "rss_article", "v0.1.0-rc1", "2026-12-06")
    with factory() as session:
        spec = graph_settings({})
        everything = scope_documents(session, spec)
        ordered = [d.id for d in export_order(session, everything)]
        # Videos, then blogs and pages, the library last; the newest first in each kind.
        assert ordered == [video, tiny, new_blog, old_blog, page, library]
        only = {d.source_type for d in scope_documents(session, spec, kinds=["video", "blog"])}
        assert only == {"youtube_transcript", "rss_article"}
    folder = tmp_path / "graph_pro"
    first = export_tasks(factory, {}, folder, ordered, limit=2, min_chars=100)
    assert first["documenti"] == 2 and first["per_tipo"] == {"video": 1, "blog": 1}
    assert [d["titolo"] for d in first["saltati_troppo_piccoli"]] == ["rss:breve"]
    # The next block starts after the documents already waiting in the folder.
    second = export_tasks(factory, {}, folder, ordered, limit=2, min_chars=100)
    assert second["gia_in_coda"] == 2 and second["documenti"] == 2
    assert second["per_tipo"] == {"blog": 1, "pagina": 1}
    third = export_tasks(factory, {}, folder, ordered, max_chars=len(TEXT) * 3, min_chars=100)
    assert third["documenti"] == 0 and third["gia_in_coda"] == 4
    assert [d["titolo"] for d in third["saltati_troppo_grandi"]] == ["library:libro"]
    names = {p.name.split("_")[0] for p in (folder / "tasks").glob("*.json")}
    assert names == {str(video), str(new_blog), str(old_blog), str(page)}


class _Row:
    def __init__(self, text):
        self.text, self.position, self.id = text, 0, None


def test_mention_ignores_spacing_accents_but_not_spelling():
    def found(name, text, variants=()):
        return mention_quote(name, [(_Row(text), None)], variants)[1] is not None

    assert found("Checkpointer", "il check pointer mette in pausa il grafo")
    assert found("ElevenLabs", "usate deepgram e utilizzate eleven labs super semplice")
    assert found("Git hook", "install the githook and every commit redraws the map")
    assert found("Perché", "e perche no")
    # Different letters are a different name: only an alias accepts them.
    assert not found("Weaviate", "avete pinecon è un altro esempio weviate mi pare")
    assert not found("Pinecone", "avete pinecon è un altro esempio")
    assert not found("CLAUDE.md", "la memoria del mio Claude. Mi spiego")
    assert not found("Andrej Karpathy", "l'idea nasce da Andrew Carpati")
    assert not found("RAG", "un dra g qualunque")
    variants = graph_settings({})["aliases"]
    spellings = name_variants("Claude Code Memory Setup", variants)
    assert "Cloud Code Memory Setup" in spellings
    assert found(
        "Claude Code Memory Setup", "a community repo Cloud Code Memory Setup by Lucas", spellings
    )


def test_mention_found_in_another_window_of_the_document(factory, cfg):
    text = "Graphify trasforma una cartella in un grafo. " + "Testo senza nomi propri. " * 150
    document_id = _source(factory, cfg, "manual:lungo", "manual", text)
    plan = plan_extraction(factory, {"graph": {"window_chars": 1}}, document_id)
    first, last = plan["windows"][0], plan["windows"][-1]
    assert len(plan["windows"]) > 1 and "Graphify" not in last[0][0].text
    empty = parse_output(answer(entities=[], relations=[], advice=[]))
    named = parse_output(
        answer(
            entities=[{"name": "Graphify", "type": "strumento", "description": "Grafi"}],
            relations=[],
            advice=[],
        )
    )
    stats_ = store_extraction(
        factory, plan["spec"], plan["document"], plan["version_id"], [(first, empty), (last, named)]
    )
    assert stats_["menzioni"] == 1 and not stats_.get("entita_senza_citazione")
    with factory() as session:
        quote = session.scalars(select(KgEvidence.quote).where(KgEvidence.kind == "mention")).one()
        assert "Graphify trasforma" in quote


def test_mention_declared_in_two_windows_is_stored_once(factory, cfg):
    """Declared in every window but written in one, a name finds the same passage each time:
    one evidence only (a copy would count twice for weight, declared area and sources).
    Written in two windows, it keeps one evidence per passage."""
    filler = "Testo senza nomi propri. " * 200
    once = _source(factory, cfg, "manual:una", "manual", "Graphify crea un grafo. " + filler)
    twice = _source(
        factory, cfg, "manual:due", "manual", "Graphify crea un grafo. " + filler + "Graphify."
    )
    named = parse_output(
        answer(
            entities=[{"name": "Graphify", "type": "strumento", "area": "RAG, ricerca e grafi"}],
            relations=[],
            advice=[],
        )
    )
    counts = {}
    for document_id in (once, twice):
        plan = plan_extraction(factory, {"graph": {"window_chars": 1}}, document_id)
        assert len(plan["windows"]) >= 3
        outputs = [(window, named) for window in plan["windows"]]
        stats_ = store_extraction(
            factory, plan["spec"], plan["document"], plan["version_id"], outputs
        )
        with factory() as session:
            rows = session.execute(
                select(KgEvidence.chunk_id, KgEvidence.quote).where(
                    KgEvidence.document_id == document_id, KgEvidence.kind == "mention"
                )
            ).all()
        assert len(set(rows)) == len(rows) == stats_["menzioni"]
        assert not stats_.get("entita_senza_citazione")
        counts[document_id] = len(rows)
    assert counts == {once: 1, twice: 2}
    with factory() as session:
        sources = {s["fonte"]: s["citazioni"] for s in related(session, "graphify")["fonti"]}
    assert sources == {"manual:una": 1, "manual:due": 2}


def test_written_spelling_accepted_and_absent_proper_names_dropped(factory, cfg):
    text = (
        "L'idea nasce da Andrew Carpati e dal suo metodo. "
        "Questo signore ha creato 90.000 schede autonome con cui scriveva i libri in Obsidian."
    )
    document_id = _source(factory, cfg, "manual:carpati", "manual", text)
    reply = answer(
        entities=[
            {"name": "Andrej Karpathy", "written": "Andrew Carpati", "type": "persona"},
            {"name": "Niklas Luhmann", "type": "persona"},  # not in the text
            {"name": "Obsidian", "written": "Obsidian", "type": "strumento"},
            {"name": "Schede autonome", "written": "schede autonome", "type": "concetto"},
        ],
        relations=[
            {
                "source": "Andrej Karpathy",
                "predicate": "collegato_a",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "L'idea nasce da Andrew Carpati e dal suo metodo",
            },
            {
                "source": "Niklas Luhmann",
                "predicate": "usa",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Questo signore ha creato 90.000 schede autonome",
            },
            {
                "source": "Schede autonome",
                "predicate": "parte_di",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Questo signore ha creato 90.000 schede autonome",
            },
        ],
        advice=[
            {
                "title": "Schede brevi",
                "about": ["Niklas Luhmann", "Obsidian"],
                "chunk": "c0",
                "quote": "Questo signore ha creato 90.000 schede autonome",
            }
        ],
    )
    result = extract_document(factory, FakeProviders(reply), {}, document_id)
    assert result["menzioni"] == 3 and result["entita_senza_citazione"] == 1
    assert result["relazioni"] == 2 and result["relazioni_scartate_nome_assente"] == 1
    assert result["consigli_su_scartati_nome_assente"] == 1 and result["consigli"] == 1
    with factory() as session:
        assert not search(session, "luhmann")
        detail = node_detail(session, "Andrew Carpati")  # the written spelling is an alias
        assert detail["nome"] == "Andrej Karpathy" and "Andrew Carpati" in detail["alias"]
        assert any(r["con"] == "Obsidian" for r in detail["relazioni"])
        from knowledge_rag.models import KgExtraction

        assert session.scalars(select(KgExtraction.stats)).one()["prompt"] == "kg-prompt-2"
    assert '"written"' in system_prompt(graph_settings({}))


def test_demo_documents_are_not_in_the_graph_scope(factory, cfg):
    real = _source(factory, cfg, "manual:vero", "manual")
    _source(factory, cfg, "demo:video:9", "youtube_transcript")
    with factory() as session:
        assert [d.id for d in scope_documents(session, graph_settings({}))] == [real]


def test_written_becomes_an_alias_only_when_specific():
    assert written_alias("Andrew Carpati", "Andrej Karpathy")
    assert written_alias("logsec", "Logseq") and written_alias("pinecon", "Pinecone")
    assert written_alias("OpenWSX", "Open VSX")
    for vague in ("Cloud", "drive", "bases", ".inv", "app", "co-work", "command line"):
        assert not written_alias(vague, "Qualcosa"), vague
    assert not written_alias("Obsidian", "Obsidian")  # same as the name


def test_vague_written_verifies_but_is_no_alias(factory, cfg):
    document_id = _source(factory, cfg, "manual:cloud", "manual", "Apri Cloud e collega il drive.")
    reply = answer(
        entities=[
            {"name": "Claude", "written": "Cloud", "type": "modello"},
            {"name": "Google Drive", "written": "drive", "type": "strumento"},
        ],
        relations=[
            {
                "source": "Claude",
                "predicate": "integra",
                "target": "Google Drive",
                "chunk": "c0",
                "quote": "Apri Cloud e collega il drive.",
            }
        ],
        advice=[],
    )
    result = extract_document(factory, FakeProviders(reply), {}, document_id)
    assert result["menzioni"] == 2 and result["relazioni"] == 1
    with factory() as session:
        assert "Cloud" not in node_detail(session, "Claude")["alias"]
        assert "drive" not in node_detail(session, "Google Drive")["alias"]


def test_written_must_look_like_the_name():
    for name, written in [
        ("Andrej Karpathy", "Andrew Carpati"),
        ("Claude", "Cloud"),
        ("Google Drive", "drive"),
        ("Logseq", "logsec"),
        ("Pinecone", "pinecon"),
        ("Open VSX", "OpenWSX"),
        ("Weaviate", "weviate"),
        ("Claude Cowork", "co-work"),
        ("RunnablePassthrough", "Run a Bail Pass Through"),
    ]:
        assert written_matches(written, name), (name, written)
    for name, written in [
        ("Niklas Luhmann", "schede"),
        ("Claude Code", "Obsidian Canvas"),
        ("Claude Code", "VS Code"),
        ("OpenAI", "Anthropic"),
    ]:
        assert not written_matches(written, name), (name, written)
    assert not written_alias("Obsidian Canvas", "Claude Code")


def _two_entities(written_luhmann, written_code):
    return answer(
        entities=[
            {"name": "Niklas Luhmann", "written": written_luhmann, "type": "persona"},
            {"name": "Claude Code", "written": written_code, "type": "strumento"},
            {"name": "Obsidian", "type": "strumento"},
        ],
        relations=[
            {
                "source": "Niklas Luhmann",
                "predicate": "usa",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Questo signore ha creato 90.000 schede in Obsidian",
            },
            {
                "source": "Claude Code",
                "predicate": "usa",
                "target": "Obsidian",
                "chunk": "c0",
                "quote": "Cloud Code apre il canvas di Obsidian Canvas",
            },
        ],
        advice=[],
    )


def test_unrelated_written_neither_verifies_nor_becomes_an_alias(factory, cfg):
    text = "Questo signore ha creato 90.000 schede in Obsidian. Cloud Code apre il canvas di Obsidian Canvas."
    document_id = _source(factory, cfg, "manual:schede", "manual", text)
    reply = _two_entities("schede", "Obsidian Canvas")
    result = extract_document(factory, FakeProviders(reply), {}, document_id)
    assert result["relazioni"] == 1 and result["relazioni_scartate_nome_assente"] == 1
    with factory() as session:
        assert not search(session, "luhmann")
        assert "Obsidian Canvas" not in node_detail(session, "Claude Code")["alias"]


def test_written_aliases_follow_the_active_extraction(factory, cfg):
    text = "Andrej Karpathy, che i sottotitoli chiamano Andrew Carpati, usa Obsidian ogni giorno."
    document_id = _source(factory, cfg, "manual:alias", "manual", text)

    def reply(written):
        return answer(
            entities=[
                {"name": "Andrej Karpathy", "written": written, "type": "persona"},
                {"name": "Obsidian", "type": "strumento"},
            ],
            relations=[
                {
                    "source": "Andrej Karpathy",
                    "predicate": "usa",
                    "target": "Obsidian",
                    "chunk": "c0",
                    "quote": "che i sottotitoli chiamano Andrew Carpati, usa Obsidian",
                }
            ],
            advice=[],
        )

    extract_document(factory, FakeProviders(reply("Andrew Carpati")), {}, document_id)
    with factory() as session:
        assert "Andrew Carpati" in node_detail(session, "Andrej Karpathy")["alias"]
    # The extraction is replaced by one without that spelling: the alias goes with it.
    extract_document(factory, FakeProviders(reply("")), {}, document_id, force=True)
    with factory() as session:
        assert "Andrew Carpati" not in node_detail(session, "Andrej Karpathy")["alias"]


def test_undeclared_or_proper_ends_need_the_document_text(factory, cfg):
    text = "Graphify disegna il grafo. " + "Testo senza nomi propri qui. " * 150
    document_id = _source(factory, cfg, "manual:estremi", "manual", text)
    plan = plan_extraction(factory, {"graph": {"window_chars": 1}}, document_id)
    first, last = plan["windows"][0], plan["windows"][-1]
    assert "Graphify" not in last[0][0].text
    quote = "Testo senza nomi propri qui"

    def rel(source, target):
        chunk = f"c{last[0][0].position}"
        return {
            "source": source,
            "predicate": "usa",
            "target": target,
            "chunk": chunk,
            "quote": quote,
        }

    data = parse_output(
        answer(
            entities=[
                {"name": "Graphify", "type": "strumento"},  # written only in the first window
                {"name": "Nomi propri", "type": "concetto"},
                {"name": "Idea astratta", "type": "concetto"},  # declared concept: as today
            ],
            relations=[
                rel("Graphify", "Nomi propri"),
                rel("Idea astratta", "Nomi propri"),
                rel("Anthropic", "Nomi propri"),  # not declared, not in the text
                rel("testo", "Graphify"),  # not declared but in the text
            ],
            advice=[],
        )
    )
    empty = parse_output(answer(entities=[], relations=[], advice=[]))
    result = store_extraction(
        factory, plan["spec"], plan["document"], plan["version_id"], [(first, empty), (last, data)]
    )
    assert result["relazioni"] == 3 and result["relazioni_scartate_nome_assente"] == 1


def test_export_rewrites_stale_tasks_and_skips_empty_documents(factory, cfg, tmp_path):
    from knowledge_rag.models import Chunk

    document_id = _document(factory, cfg)
    folder = tmp_path / "graph_pro"
    assert export_tasks(factory, {}, folder, [document_id])["documenti"] == 1
    assert export_tasks(factory, {}, folder, [document_id])["gia_in_coda"] == 1
    # A task written by an older prompt (and its answer) is replaced, not kept.
    task_path = next((folder / "tasks").glob("*.json"))
    task = json.loads(task_path.read_text(encoding="utf-8"))
    task_path.write_text(json.dumps({**task, "prompt_version": "kg-prompt-1"}), encoding="utf-8")
    (folder / "results").mkdir()
    (folder / "results" / task_path.name).write_text("{}", encoding="utf-8")
    again = export_tasks(factory, {}, folder, [document_id])
    assert again["task_vecchi_rifatti"] == 1 and again["documenti"] == 1
    assert json.loads(task_path.read_text(encoding="utf-8"))["prompt_version"] == "kg-prompt-2"
    assert not (folder / "results" / task_path.name).exists()
    assert export_tasks(factory, {}, folder, [document_id], force=True)["task_vecchi_rifatti"] == 1
    # A document without text is reported and does not use the limit.
    empty = _source(factory, cfg, "manual:vuoto", "manual")
    with factory.begin() as session:
        version = session.get(Document, empty).active_version_id
        from knowledge_rag.models import ChunkSegment

        ids = select(Chunk.id).where(Chunk.version_id == version)
        session.execute(ChunkSegment.__table__.delete().where(ChunkSegment.chunk_id.in_(ids)))
        session.execute(Chunk.__table__.delete().where(Chunk.version_id == version))
    other = _source(factory, cfg, "manual:altro", "manual", TEXT + " Altro.")
    result = export_tasks(factory, {}, tmp_path / "altro", [empty, other], limit=1)
    assert [d["titolo"] for d in result["saltati_vuoti"]] == ["manual:vuoto"]
    assert result["documenti"] == 1


def test_demo_extractions_out_of_coverage_and_removable(factory, cfg):
    demo = _source(factory, cfg, "demo:readme:9", "github_readme")
    extract_document(factory, FakeProviders(answer()), {}, demo)
    with factory.begin() as session:
        assert coverage(session)["documenti_estratti"] == 0
        assert search(session, "graphify")
        assert drop_demo_extractions(session) == 1
    with factory() as session:
        assert not search(session, "graphify")


# ------------------------------------------------------------------------------ graph build
def _ordered_sources(factory, cfg):
    """The documents of test_export_order_kinds_limit_and_size, in the export order."""
    sources = [
        ("library:libro", "library_pdf", TEXT * 6, "2026-12-10"),
        ("rss:vecchio", "rss_article", TEXT, "2026-11-01"),
        ("rss:nuovo", "rss_article", TEXT, "2026-12-05"),
        ("web:pagina", "web_page", TEXT, "2026-12-09"),
        ("youtube:abcdefghijk", "youtube_transcript", TEXT, "2026-10-01"),
        ("rss:breve", "rss_article", "v0.1.0-rc1", "2026-12-06"),
    ]
    for key, source_type, text, seen in sources:
        _source(factory, cfg, key, source_type, text, seen)
    with factory() as session:
        return [d.id for d in export_order(session, scope_documents(session, graph_settings({})))]


def _titles(items):
    return [d["titolo"] for d in items]


def test_build_skips_like_pro_export_and_skipped_do_not_count(factory, cfg, tmp_path):
    ordered = _ordered_sources(factory, cfg)  # video, breve, nuovo, vecchio, pagina, libro
    extract_document(factory, FakeProviders(answer()), {}, ordered[0])  # the video: done
    filters = {"limit": 2, "min_chars": 100, "max_chars": len(TEXT) * 3}
    plan = estimate_build(factory, {}, ordered, **filters)
    assert plan["documenti"] == 2 and plan["finestre"] == plan["chiamate"] == 2
    assert plan["token_circa"] == plan["caratteri"] // 4 > 0
    assert plan["per_tipo"] == {"blog": 2} and plan["gia_estratti"] == 1
    assert plan["saltati_troppo_piccoli"] == [
        {"document_id": str(ordered[1]), "titolo": "rss:breve", "caratteri": len("v0.1.0-rc1")}
    ]
    # Same documents, measured the same way, as the Claude plan export with the same filters.
    exported = export_tasks(factory, {}, tmp_path / "graph_pro", ordered, **filters)
    assert exported["per_tipo"] == plan["per_tipo"] and exported["finestre"] == 2
    assert exported["caratteri"] == plan["caratteri"]
    assert exported["saltati_troppo_piccoli"] == plan["saltati_troppo_piccoli"]

    providers = FakeProviders(answer())
    first = build_graph(factory, providers, {}, ordered, **filters)
    assert first["documenti_estratti"] == 2 and first["chiamate"] == 2 and providers.calls == 2
    assert first["gia_estratti"] == 1 and _titles(first["saltati_troppo_piccoli"]) == ["rss:breve"]
    assert first["errori"] == 0 and first["tetto_raggiunto"] is None
    assert first["spesa_eur"] == 0  # fake provider: nothing billed
    # The next run starts after the documents done: the page, then the library is too big.
    second = build_graph(factory, providers, {}, ordered, **filters)
    assert second["documenti_estratti"] == 1 and second["gia_estratti"] == 3
    assert _titles(second["saltati_troppo_grandi"]) == ["library:libro"]
    with factory() as session:
        assert stats(session)["documenti_estratti"] == 4
    assert estimate_build(factory, {}, ordered, **filters)["documenti"] == 0


class ThreadedProviders(FakeProviders):
    """Fake model for parallel runs: the first two calls must be in flight together."""

    def __init__(self, reply, fail=(), budget_after=None, error=None):
        import threading

        super().__init__(reply)
        self.fail, self.budget_after = fail, budget_after
        self.error = error or (lambda: RuntimeError("Connection reset by peer"))
        self.lock, self.threads = threading.Lock(), set()
        self.together = threading.Barrier(2, timeout=10)

    def complete(
        self, system, user, max_tokens=800, purpose=None, model=None, validate=None, thinking=None
    ):
        import threading

        from knowledge_rag.providers import BudgetExceeded

        with self.lock:
            self.calls += 1
            call = self.calls
            self.threads.add(threading.current_thread().name)
        if call <= 2:
            self.together.wait()  # sequential calls would never meet here
        title = user.splitlines()[0].removeprefix("Titolo: ")
        if self.budget_after is not None and title != self.budget_after:
            raise BudgetExceeded("Monthly budget reached")
        if title in self.fail:
            raise self.error()
        return self.reply


def test_build_in_parallel_stores_in_main_thread_and_survives_an_error(factory, cfg, monkeypatch):
    import threading

    from knowledge_rag import kgraph

    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(4)]
    stored_in = []
    store = kgraph.store_extraction

    def recording_store(*args, **kwargs):
        stored_in.append(threading.current_thread() is threading.main_thread())
        return store(*args, **kwargs)

    monkeypatch.setattr(kgraph, "store_extraction", recording_store)
    providers = ThreadedProviders(answer(), fail={"manual:doc1"})
    messages = []
    result = build_graph(factory, providers, {}, ids, workers=2, report=messages.append)
    assert result["documenti_estratti"] == 3 and result["errori"] == 1
    assert result["documenti_con_errore"] == [
        {
            "document_id": str(ids[1]),
            "titolo": "manual:doc1",
            "errore": "RuntimeError: Connection reset by peer",
        }
    ]
    assert result["fermato_per_errori"] is None  # one error: the others go on
    assert providers.calls == 4 and len(providers.threads) == 2
    assert stored_in == [True, True, True]  # every store in the main thread
    assert sorted(m["document"] for m in messages if isinstance(m, dict)) == [
        "manual:doc0",
        "manual:doc2",
        "manual:doc3",
    ]
    assert f"{ids[1]}: errore RuntimeError: Connection reset by peer" in messages
    with factory() as session:
        assert stats(session)["documenti_estratti"] == 3


def test_build_stops_sending_documents_at_the_budget(factory, cfg):
    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(4)]
    # doc0 is answered, doc1 meets the budget: doc2 and doc3 are never sent.
    providers = ThreadedProviders(answer(), budget_after="manual:doc0")
    messages = []
    result = build_graph(factory, providers, {}, ids, workers=2, report=messages.append)
    assert providers.calls == 2
    assert result["documenti_estratti"] == 1 and result["errori"] == 0
    assert result["tetto_raggiunto"] == "Monthly budget reached"
    assert _titles(result["fermati_dal_tetto"]) == ["manual:doc1"]
    assert "Tetto di spesa raggiunto: Monthly budget reached" in messages
    # One at a time: the run ends at the first document that meets the budget.
    ids_more = [
        _source(factory, cfg, f"manual:altro{n}", "manual", f"{TEXT} {n}.") for n in range(2)
    ]
    sequential = FakeProviders(answer())

    def budget(*args, **kwargs):
        from knowledge_rag.providers import BudgetExceeded

        sequential.calls += 1
        raise BudgetExceeded("Daily provider-call limit reached")

    sequential.complete = budget
    result = build_graph(factory, sequential, {}, ids_more, workers=1)
    assert sequential.calls == 1 and result["documenti_estratti"] == 0
    assert result["tetto_raggiunto"] == "Daily provider-call limit reached"


def test_build_retries_rate_limited_calls_but_not_timeouts(factory, cfg):
    """A 429/529/5xx is sent again in the same run after a growing wait, 3 times at most;
    refused every time, the call stays "retryable" and the next build sends it again. A read
    timeout (the provider may have billed it) leaves it "failed": blocked until reviewed."""
    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.models import ProviderCall
    from knowledge_rag.providers import Providers

    cfg = anthropic_cfg(cfg)
    limited = _source(factory, cfg, "manual:limitato", "manual", TEXT + " Uno.")
    slow = _source(factory, cfg, "manual:lento", "manual", TEXT + " Due.")
    busy = _source(factory, cfg, "manual:saturo", "manual", TEXT + " Tre.")
    ids = [limited, slow, busy]
    answers = {
        "manual:limitato": [429, 529, 200],
        "manual:lento": ["timeout", 200],
        "manual:saturo": [429, 503, 529, 429, 200],
    }
    requests, pauses = [], []

    def handler(request):
        title = json.loads(request.content)["messages"][0]["content"].splitlines()[0][8:]
        requests.append(title)
        outcome = answers[title].pop(0)
        if outcome == "timeout":
            raise httpx.ReadTimeout("read timeout", request=request)
        if outcome != 200:
            return httpx.Response(outcome, json={"error": {"type": "rate_limit_error"}})
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": answer()}],
                "usage": {"input_tokens": 1500, "output_tokens": 200},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        providers = Providers(cfg, factory, client=client)
        first = build_graph(factory, providers, {}, ids, sleep=pauses.append)
        # limitato: answered at the third attempt; saturo: refused 4 times (3 waits).
        assert pauses == [15, 45, 15, 45, 90]
        assert first["documenti_estratti"] == 1 and first["errori"] == 2
        assert [
            (e["titolo"], e["errore"].split(":")[0]) for e in first["documenti_con_errore"]
        ] == [("manual:lento", "ReadTimeout"), ("manual:saturo", "RetryableProviderError")]
        assert first["fermato_per_errori"] is None
        with factory() as session:
            calls = {c.state: c.cost_eur for c in session.scalars(select(ProviderCall))}
        assert set(calls) == {"done", "failed", "retryable"} and calls["retryable"] == 0
        # The timed-out call may have been billed: its estimate stays in the month's spend.
        assert calls["failed"] > 0 and calls["done"] > 0
        assert first["spesa_eur"] == pytest.approx(calls["done"] + calls["failed"], abs=1e-6)
        second = build_graph(factory, providers, {}, ids, sleep=pauses.append)
    assert requests == ["manual:limitato"] * 3 + ["manual:lento"] + ["manual:saturo"] * 5
    assert pauses == [15, 45, 15, 45, 90]  # the second run is answered at once
    assert second["documenti_estratti"] == 1 and second["gia_estratti"] == 1
    assert second["errori"] == 1
    assert second["documenti_con_errore"][0]["errore"] == (
        "ProviderCallFailed: Previous provider call failed; review before explicit retry"
    )
    with factory() as session:
        done = session.scalars(select(ProviderCall).where(ProviderCall.state == "done")).all()
    assert len(done) == 2
    assert second["spesa_eur"] == pytest.approx(
        sum(c.cost_eur for c in done) - calls["done"], abs=1e-6
    )


def test_ask_model_sends_again_only_the_rate_limited_window(factory, cfg):
    from knowledge_rag.kgraph import ask_model, user_prompt
    from knowledge_rag.providers import RetryableProviderError

    text = "Graphify trasforma una cartella in un grafo. " + "Testo senza nomi propri. " * 150
    document_id = _source(factory, cfg, "manual:finestre", "manual", text)
    plan = plan_extraction(factory, {"graph": {"window_chars": 1}}, document_id)
    windows = [user_prompt(plan["document"], batch) for batch in plan["windows"]]
    assert len(windows) >= 2
    asked, refused = [], {2, 3}  # the second window: refused twice, then answered

    class Limited(FakeProviders):
        def complete(
            self,
            system,
            user,
            max_tokens=800,
            purpose=None,
            model=None,
            validate=None,
            thinking=None,
        ):
            asked.append(user)
            if len(asked) in refused:
                raise RetryableProviderError("Provider HTTP 429")
            return self.reply

    reply, pauses = answer(entities=[], relations=[], advice=[]), []
    outputs = ask_model(Limited(reply), plan, sleep=pauses.append)
    # The first window is not asked again; the second is sent until answered.
    assert asked == [windows[0], windows[1], windows[1], windows[1], *windows[2:]]
    assert pauses == [15, 45] and len(outputs) == len(windows)
    # Refused at every attempt: the error goes up after the last wait.
    asked.clear()
    refused.update(range(1, 10))
    with pytest.raises(RetryableProviderError):
        ask_model(Limited(reply), plan, waits=(1, 2, 3), sleep=pauses.append)
    assert asked == [windows[0]] * 4 and pauses == [15, 45, 1, 2, 3]


def _anthropic_reply(text, input_tokens=1500, output_tokens=200):
    import httpx

    return httpx.Response(
        200,
        json={
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        },
    )


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_build_stops_at_a_request_the_provider_refuses(factory, cfg, status):
    """Bad key, permission, model or parameter: every document would fail the same way. No
    new document is sent. The refused call was neither processed nor billed: it is released
    ("retryable", cost 0) and the next run, once the configuration is fixed, sends it again
    and starts from the documents not sent, which are not errors."""
    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.models import ProviderCall
    from knowledge_rag.providers import Providers

    cfg = anthropic_cfg(cfg)
    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(4)]
    refusing, requests, messages = [True], [], []

    def handler(request):
        requests.append(1)
        if refusing[0]:
            return httpx.Response(status, json={"error": {"type": "invalid_request_error"}})
        return _anthropic_reply(answer())

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        providers = Providers(cfg, factory, client=client)
        first = build_graph(factory, providers, {}, ids, report=messages.append)
        assert len(requests) == 1
        assert first["documenti_estratti"] == 0 and first["errori"] == 1
        assert _titles(first["documenti_con_errore"]) == ["manual:doc0"]
        assert first["documenti_con_errore"][0]["errore"].startswith(
            f"ProviderHTTPError: Provider HTTP {status}"
        )
        assert f"Provider HTTP {status}" in first["fermato_per_errori"]
        assert f"Invio di nuovi documenti fermato: {first['fermato_per_errori']}" in messages
        with factory() as session:
            calls = [(c.state, c.cost_eur) for c in session.scalars(select(ProviderCall))]
        assert calls == [("retryable", 0)] and first["spesa_eur"] == 0
        refusing[0] = False  # configuration fixed
        second = build_graph(factory, providers, {}, ids)
    # doc0 is sent again with the others: nothing waits for a review.
    assert second["documenti_estratti"] == 4 and second["errori"] == 0
    assert second["fermato_per_errori"] is None and len(requests) == 5
    with factory() as session:
        assert {c.state for c in session.scalars(select(ProviderCall))} == {"done"}


def test_build_in_parallel_stores_the_running_documents_after_a_refused_request(factory, cfg):
    import time

    from knowledge_rag.providers import ProviderHTTPError

    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(4)]

    class SlowSecond(ThreadedProviders):
        def complete(self, system, user, **kwargs):
            reply = super().complete(system, user, **kwargs)
            time.sleep(0.5)  # doc1 is answered after doc0 is refused
            return reply

    providers = SlowSecond(
        answer(),
        fail={"manual:doc0"},
        error=lambda: ProviderHTTPError(401, "Provider HTTP 401: invalid x-api-key"),
    )
    result = build_graph(factory, providers, {}, ids, workers=2)
    assert providers.calls == 2  # doc0 and doc1 were in flight; doc2 and doc3 never sent
    assert result["documenti_estratti"] == 1 and result["errori"] == 1
    assert _titles(result["documenti_con_errore"]) == ["manual:doc0"]
    assert "Provider HTTP 401" in result["fermato_per_errori"]
    with factory() as session:
        assert stats(session)["documenti_estratti"] == 1


class ScriptedProviders(FakeProviders):
    """Fake model answering by document title: the exception given for it, or the reply."""

    def __init__(self, reply, outcomes):
        super().__init__(reply)
        self.outcomes, self.asked = outcomes, []

    def complete(
        self, system, user, max_tokens=800, purpose=None, model=None, validate=None, thinking=None
    ):
        title = user.splitlines()[0].removeprefix("Titolo: ")
        self.calls += 1
        self.asked.append(title)
        if self.outcomes.get(title) is not None:
            raise self.outcomes[title]
        return self.reply


def test_build_stops_after_errors_in_a_row(factory, cfg):
    """5 errors in a row stop sending documents. Answers that are not JSON and calls that
    failed or were left in flight by an earlier run concern one document: they neither count
    nor reset the streak. A stored document resets it."""
    from knowledge_rag.enrichment import EnrichmentError
    from knowledge_rag.providers import ProviderCallFailed, ProviderCallUncertain

    def run(prefix, kinds):
        errors = {
            "R": lambda: RuntimeError("Connection reset by peer"),
            "E": lambda: EnrichmentError("Risposta non JSON"),
            "F": lambda: ProviderCallFailed("Previous provider call failed"),
            "U": lambda: ProviderCallUncertain("Provider request has uncertain outcome"),
            "ok": lambda: None,
        }
        ids, outcomes = [], {}
        for n, kind in enumerate(kinds):
            title = f"manual:{prefix}{n}"
            ids.append(_source(factory, cfg, title, "manual", f"{TEXT} {prefix} {n}."))
            outcomes[title] = errors[kind]()
        providers = ScriptedProviders(answer(), outcomes)
        return providers, build_graph(factory, providers, {}, ids)

    providers, result = run("a", ["R", "R", "R", "E", "F", "U", "R", "R", "ok"])
    assert len(providers.asked) == 8  # the 5th RuntimeError stops: a8 is never sent
    assert result["errori"] == 8 and result["documenti_estratti"] == 0
    assert result["fermato_per_errori"] == (
        "5 errori di fila, l'ultimo: RuntimeError: Connection reset by peer"
    )
    assert "manual:a8" not in _titles(result["documenti_con_errore"])
    providers, result = run("b", ["R", "R", "R", "R", "ok", "R", "R", "R", "R", "ok"])
    assert len(providers.asked) == 10 and result["fermato_per_errori"] is None
    assert result["errori"] == 8 and result["documenti_estratti"] == 2


def test_build_stops_after_invalid_answers_in_a_row(factory, cfg):
    """10 answers that are not valid (EnrichmentError) with no document stored in between
    stop sending documents: a model that never answers in the format would pay one call per
    document and store nothing. The other errors neither count nor reset this series; a
    stored document resets it."""
    from knowledge_rag.enrichment import EnrichmentError
    from knowledge_rag.kgraph import MAX_CONSECUTIVE_ERRORS, MAX_CONSECUTIVE_INVALID
    from knowledge_rag.providers import ProviderCallFailed

    assert MAX_CONSECUTIVE_INVALID == 10 and MAX_CONSECUTIVE_ERRORS == 5

    def run(prefix, kinds):
        errors = {
            "E": lambda: EnrichmentError("Grafo: JSON non valido"),
            "R": lambda: RuntimeError("Connection reset by peer"),
            "F": lambda: ProviderCallFailed("Previous provider call failed"),
            "ok": lambda: None,
        }
        ids, outcomes = [], {}
        for n, kind in enumerate(kinds):
            title = f"manual:{prefix}{n}"
            ids.append(_source(factory, cfg, title, "manual", f"{TEXT} {prefix} {n}."))
            outcomes[title] = errors[kind]()
        providers = ScriptedProviders(answer(), outcomes)
        return providers, build_graph(factory, providers, {}, ids)

    providers, result = run("a", ["E"] * 4 + ["R", "F"] + ["E"] * 6 + ["ok"])
    assert len(providers.asked) == 12  # stopped at the 10th invalid answer: a12 never sent
    assert result["errori"] == 12 and result["documenti_estratti"] == 0
    assert result["fermato_per_errori"] == (
        "10 risposte non valide di fila, l'ultima: EnrichmentError: Grafo: JSON non valido"
    )
    assert "manual:a12" not in _titles(result["documenti_con_errore"])
    providers, result = run("b", ["E"] * 9 + ["ok"] + ["E"] * 9 + ["ok"])
    assert len(providers.asked) == 20 and result["fermato_per_errori"] is None
    assert result["errori"] == 18 and result["documenti_estratti"] == 2


def test_build_counts_an_error_while_planning_a_document(factory, cfg, tmp_path, monkeypatch):
    from knowledge_rag import kgraph

    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(3)]
    plan, broken, planned = kgraph.plan_extraction, {ids[1]}, []

    def planning(factory_, config, document_id, force=False):
        planned.append(document_id)
        if document_id in broken:
            raise ValueError("versione attiva mancante")
        return plan(factory_, config, document_id, force)

    monkeypatch.setattr(kgraph, "plan_extraction", planning)
    messages = []
    result = build_graph(factory, FakeProviders(answer()), {}, ids, report=messages.append)
    assert result["documenti_estratti"] == 2 and result["errori"] == 1
    assert result["documenti_con_errore"] == [
        {
            "document_id": str(ids[1]),
            "titolo": "manual:doc1",
            "errore": "ValueError: versione attiva mancante",
        }
    ]
    assert f"{ids[1]}: errore ValueError: versione attiva mancante" in messages
    # The Claude plan export lets the error out, as before.
    with pytest.raises(ValueError, match="versione attiva mancante"):
        export_tasks(factory, {}, tmp_path / "graph_pro", ids)
    # Planning errors count for the errors in a row too: the selection ends at the 5th.
    more = [_source(factory, cfg, f"manual:rotto{n}", "manual", f"{TEXT} {n}.") for n in range(7)]
    broken.update(more)
    planned.clear()
    providers = FakeProviders(answer())
    result = build_graph(factory, providers, {}, more)
    assert planned == more[:5] and providers.calls == 0
    assert result["errori"] == 5 and result["fermato_per_errori"].startswith("5 errori di fila")


def _provider_call(key, purpose, cost, **extra):
    from knowledge_rag.models import ProviderCall

    return ProviderCall(
        cache_key=key,
        kind="chat",
        model="claude-haiku-5-5",
        state="done",
        purpose=purpose,
        cost_eur=cost,
        **extra,
    )


def test_build_spend_counts_only_the_graph_calls_of_the_run(factory, cfg):
    """spesa_eur: the "graph" calls reserved during the run, the paid unusable answers too;
    not the older calls, nor what other processes spend meanwhile."""
    from datetime import timedelta

    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.models import ProviderCall, now
    from knowledge_rag.providers import Providers

    cfg = anthropic_cfg(cfg)
    cut = _source(factory, cfg, "manual:troncato", "manual", TEXT + " Uno.")
    good = _source(factory, cfg, "manual:buono", "manual", TEXT + " Due.")
    with factory.begin() as session:
        session.add(_provider_call("old", "graph", 0.2, created_at=now() - timedelta(hours=1)))
    texts = {"manual:troncato": '{"entities": [{"name": "Obsid', "manual:buono": answer()}

    def handler(request):
        title = json.loads(request.content)["messages"][0]["content"].splitlines()[0][8:]
        with factory.begin() as session:  # another process spends meanwhile
            session.add(_provider_call(f"radar {title}", "radar", 0.1))
        return _anthropic_reply(texts[title], output_tokens=4000)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = build_graph(factory, Providers(cfg, factory, client=client), {}, [cut, good])
    assert result["documenti_estratti"] == 1 and result["errori"] == 1
    with factory() as session:
        rows = session.scalars(
            select(ProviderCall).where(
                ProviderCall.purpose == "graph", ProviderCall.cache_key != "old"
            )
        ).all()
    costs = {c.state: c.cost_eur for c in rows}
    assert set(costs) == {"invalid", "done"} and min(costs.values()) > 0
    assert result["spesa_eur"] == pytest.approx(costs["invalid"] + costs["done"], abs=1e-6)


def test_cli_graph_build_measures_the_areas_apart(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    from knowledge_rag import cli, kgraph

    _source(factory, cfg, "rss:nuovo", "rss_article", TEXT)
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    monkeypatch.setattr(cli, "Providers", lambda cfg_, factory_: FakeProviders(answer()))

    def named_areas(factory_, providers, config, name=True):
        with factory_.begin() as session:
            session.add(_provider_call("area name", "graph", 0.25))  # naming an area
            session.add(_provider_call("chat", "chat_answer", 0.5))  # someone else
        return 1

    monkeypatch.setattr(kgraph, "compute_areas", named_areas)
    run = CliRunner().invoke(cli.app, ["graph", "build", "--all", "--tipo", "blog"])
    assert run.exit_code == 0, run.output
    summary = _json_values(run.output)[-1]
    assert summary["documenti_estratti"] == 1 and summary["aree_trovate"] == 1
    assert summary["spesa_eur"] == 0  # the areas are measured apart
    assert summary["spesa_aree_eur"] == pytest.approx(0.25, abs=1e-6)


def test_build_asks_again_after_an_invalid_answer(factory, cfg):
    """An answer that is not JSON (e.g. cut by max_tokens) does not stay in the cache: the
    next build sends the same request again and stores the document."""
    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.models import ProviderCall
    from knowledge_rag.providers import Providers

    cfg = anthropic_cfg(cfg)
    document = _source(factory, cfg, "manual:troncato", "manual", TEXT + " Tre.")
    texts = ['{"entities": [{"name": "Obsid', answer()]
    requests = []

    def handler(request):
        requests.append(1)
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": texts.pop(0)}],
                "usage": {"input_tokens": 1500, "output_tokens": 4000},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        providers = Providers(cfg, factory, client=client)
        first = build_graph(factory, providers, {}, [document])
        assert first["documenti_estratti"] == 0 and first["errori"] == 1
        assert first["documenti_con_errore"][0]["errore"].startswith("EnrichmentError")
        second = build_graph(factory, providers, {}, [document])
    assert len(requests) == 2
    assert second["documenti_estratti"] == 1 and second["errori"] == 0
    with factory() as session:
        states = sorted(c.state for c in session.scalars(select(ProviderCall)))
    assert states == ["done", "invalid"]  # the paid, unusable answer still counts


def test_build_in_parallel_with_the_real_provider_on_postgres(factory, cfg):
    """Each worker thread reserves and settles its calls in its own sessions, under the
    advisory lock: every call is booked once and every document is stored."""
    import threading

    import httpx
    from test_radar_db import anthropic_cfg

    from knowledge_rag.models import ProviderCall
    from knowledge_rag.providers import Providers

    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Concurrent sessions need PostgreSQL (the SQLite fixture shares one link)")
    cfg = anthropic_cfg(cfg)
    ids = [_source(factory, cfg, f"manual:doc{n}", "manual", f"{TEXT} Nota {n}.") for n in range(6)]
    lock, threads = threading.Lock(), set()

    def handler(request):
        with lock:
            threads.add(threading.current_thread().name)
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": answer()}],
                "usage": {"input_tokens": 1500, "output_tokens": 200},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        providers = Providers(cfg, factory, client=client)
        result = build_graph(factory, providers, {}, ids, workers=3)
    assert result["documenti_estratti"] == 6 and result["errori"] == 0
    assert len(threads) > 1
    with factory() as session:
        calls = session.scalars(select(ProviderCall)).all()
        assert len(calls) == 6 and {c.state for c in calls} == {"done"}
        assert result["spesa_eur"] == pytest.approx(sum(c.cost_eur for c in calls), abs=1e-6)
        assert stats(session)["documenti_estratti"] == 6


def _json_values(output):
    decoder, values, at = json.JSONDecoder(), [], 0
    while (start := output.find("{", at)) >= 0:
        value, at = decoder.raw_decode(output, start)
        values.append(value)
    return values


def test_cli_graph_build_filters_dry_run_and_parallel(factory, cfg, monkeypatch):
    from typer.testing import CliRunner

    from knowledge_rag import cli

    ordered = _ordered_sources(factory, cfg)
    monkeypatch.setattr(cli, "settings", lambda: cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    providers = FakeProviders(answer())
    monkeypatch.setattr(cli, "Providers", lambda cfg_, factory_: providers)
    runner = CliRunner()
    wrong = runner.invoke(cli.app, ["graph", "build", "--all", "--tipo", "podcast", "--dry-run"])
    assert wrong.exit_code != 0 and "Tipo sconosciuto" in wrong.output
    args = ["graph", "build", "--all", "--tipo", "blog", "--tipo", "biblioteca"]
    dry = runner.invoke(cli.app, [*args, "--min-chars", "100", "--max-chars", "1000", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    plan = json.loads(dry.output)
    assert plan["documenti"] == 2 and plan["per_tipo"] == {"blog": 2}
    assert _titles(plan["saltati_troppo_piccoli"]) == ["rss:breve"]
    assert _titles(plan["saltati_troppo_grandi"]) == ["library:libro"]
    assert providers.calls == 0  # a dry run never calls the model
    run = runner.invoke(cli.app, [*args, "--min-chars", "100", "--limit", "1", "--paralleli", "2"])
    assert run.exit_code == 0, run.output
    *documents, summary = _json_values(run.output)
    assert [d["document"] for d in documents] == ["rss:nuovo"]  # the newest blog first
    assert summary["documenti_estratti"] == 1 and summary["errori"] == 0
    assert summary["aree_trovate"] >= 0 and summary["spesa_eur"] == 0
    with factory() as session:
        assert stats(session)["documenti_estratti"] == 1
        assert ordered[2] in {e.document_id for e in session.scalars(select(KgEvidence))}
