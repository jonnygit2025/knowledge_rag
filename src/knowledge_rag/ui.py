"""Local Streamlit UI. Reruns never schedule automatic synchronization jobs."""

import base64
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import streamlit as st
import yaml
from sqlalchemy import select

from knowledge_rag import backlog
from knowledge_rag import kgraph as kg
from knowledge_rag.config import settings
from knowledge_rag.db import session_factory
from knowledge_rag.events import SECTIONS, source_line, week_title
from knowledge_rag.export import markdown, paragraphs
from knowledge_rag.jobs import (
    add_videos,
    enqueue,
    enqueue_sync,
    load_config,
    retry_job,
    whisper_failing,
    whisper_paused_until,
    whisper_settings,
    whisper_stalled,
)
from knowledge_rag.models import (
    Channel,
    Correction,
    Digest,
    Document,
    DocumentLink,
    Job,
    Manifest,
    Notification,
    Outbox,
    ProviderCall,
    Segment,
    Version,
    Video,
    now,
)
from knowledge_rag.providers import Providers, month_spend
from knowledge_rag.radar import item_counts, radar_rows
from knowledge_rag.report import render_pdf, render_report_html, report_data
from knowledge_rag.report_editor import annotated_report_html
from knowledge_rag.retrieval import retrieve
from knowledge_rag.vectors import VectorIndex
from knowledge_rag.weekly import event_sources, week_events

ROME = ZoneInfo("Europe/Rome")


def local(value):
    if value is None:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(ROME).strftime("%d/%m/%Y %H:%M")


def utc_day(value):
    return datetime.combine(value, time.min, ROME).astimezone(UTC)


ARCHIVE_DOCUMENT = "archive_document"  # selected document id (string), shared with the Radar


def selected_document(session, include_withdrawn=False, key=None):
    """Document chosen in a selectbox; with `key` the choice can be set from another page."""
    query = select(Document).order_by(Document.first_seen_at.desc())
    if not include_withdrawn:
        query = query.where(Document.enabled.is_(True))
    documents = {str(d.id): d for d in session.scalars(query)}
    if not documents:
        st.info("Archivio vuoto. Carica la demo oppure importa un documento.")
        return None
    if key:
        request = st.session_state.get(key + ":request")  # set by open_in_archive
        if request in documents:
            st.session_state[key] = st.session_state.pop(key + ":request")
        elif request and (include_withdrawn or session.get(Document, uuid.UUID(request)) is None):
            st.session_state.pop(key + ":request")
            st.warning("Il documento richiesto non esiste più.")
        elif request:
            # Kept until the withdrawn documents are shown, then selected.
            st.info(
                "Il documento richiesto è stato ritirato: spunta "
                "“Mostra anche documenti ritirati” per vederlo."
            )
        if st.session_state.get(key) not in (None, *documents):
            st.session_state.pop(key)  # e.g. a withdrawn document, now hidden again
    chosen = st.selectbox(
        "Documento",
        list(documents),
        format_func=lambda i: f"{documents[i].title} · {i[:8]}",
        key=key,
        # Choosing another document drops a pending request for a withdrawn one.
        on_change=(lambda: st.session_state.pop(key + ":request", None)) if key else None,
    )
    return documents[chosen]


def open_in_archive(document_id):
    """Button callback: runs before the next rerun, so it may set the widgets' state."""
    st.session_state["page"] = "Archivio"
    st.session_state[ARCHIVE_DOCUMENT + ":request"] = str(document_id)


def main():
    st.set_page_config(page_title="Knowledge RAG", page_icon="📚", layout="wide")
    cfg, factory = settings(), session_factory()
    st.title("Knowledge RAG")
    st.caption("Archivio personale con versioni, grafi documentali e fonti verificabili")
    page = st.sidebar.radio(
        "Apri",
        [
            "Radar",
            "Digest",
            "Novità",
            "Archivio",
            "Grafo",
            "Chat",
            "Elaborazioni",
            "Problematiche e miglioramenti",
            "Design",
            "Configurazione",
        ],
        key="page",
    )
    st.sidebar.caption("PostgreSQL: dati canonici · Qdrant: indice ricostruibile")
    if cfg.embedding_provider == "demo":
        st.sidebar.info(
            "Modalità demo: vettori deterministici e passaggi citati. Nessuna chiamata a pagamento."
        )
    if st.sidebar.button("Aggiorna fonti"):
        with factory.begin() as session:
            job = enqueue_sync(session, cfg)
            st.sidebar.success(f"Aggiornamento: {job.state}")
    if st.sidebar.button("Ricarica vista"):
        st.rerun()
    if page != "Archivio":
        # A request to open a withdrawn document lasts only while its notice is on screen.
        st.session_state.pop(ARCHIVE_DOCUMENT + ":request", None)
    with factory() as session:
        if page == "Radar":
            radar_view(session, cfg)
        elif page == "Digest":
            digest_view(session, cfg)
        elif page == "Novità":
            news(session, cfg)
        elif page == "Archivio":
            archive(session, cfg, factory)
        elif page == "Grafo":
            graph_view(session, cfg, factory)
        elif page == "Chat":
            chat(session, cfg, factory)
        elif page == "Elaborazioni":
            jobs_view(session, factory, cfg)
        elif page == "Problematiche e miglioramenti":
            backlog_view(cfg)
        elif page == "Design":
            design_view(session, cfg, factory)
        else:
            configuration(session, cfg)


KIND_LABELS = {
    "video": "Video",
    "article": "Articolo",
    "newsletter_story": "Newsletter",
}
NOVELTY_LABELS = {
    "announcement": "🆕 Annuncio",
    "update": "🔄 Aggiornamento",
    "tutorial": "🛠️ Tutorial",
    "analysis": "🔍 Analisi",
    "opinion": "💬 Opinione",
    "other": "• Altro",
}


TRACK_LABELS = {
    "whisper": "trascrizione fatta sul tuo PC con Whisper",
    "auto": "sottotitoli automatici di YouTube",
    "manual": "sottotitoli di YouTube",
}


def text_documents(session, document_ids):
    """For each document: (active version id or None, track type, video acquisition status).

    Two queries.

    Only small columns are read: a version's text can be a whole book.
    """
    if not document_ids:
        return {}
    rows = session.execute(
        select(Document.id, Document.active_version_id, Video.acquisition_status)
        .outerjoin(Video, Video.id == Document.video_id)
        .where(Document.id.in_(document_ids))
    ).all()
    version_ids = [row.active_version_id for row in rows if row.active_version_id]
    metadata = (
        dict(
            session.execute(
                select(Version.id, Version.metadata_json).where(Version.id.in_(version_ids))
            ).all()
        )
        if version_ids
        else {}
    )
    return {
        row.id: (
            row.active_version_id,
            (metadata.get(row.active_version_id) or {}).get("track_type"),
            row.acquisition_status,
        )
        for row in rows
    }


def text_origin(item, enrichment, document):
    """Where a video's text comes from and whether the summary used it; None otherwise."""
    if item.kind != "video" or document is None:
        return None
    active, track, status = document
    if active is None:
        return f"Testo: trascrizione non ancora disponibile (stato: {status or 'sconosciuto'})."
    origin = "Testo: " + TRACK_LABELS.get(track, "importato a mano") + "."
    if enrichment.version_id != active:
        # No text yet when analysed, or a text replaced since (e.g. Ritenta).
        origin += (
            " Riassunto fatto solo su titolo e descrizione"
            if enrichment.version_id is None
            else " Riassunto fatto su un testo precedente"
        )
        if item.state == "new":
            origin += ": in attesa di nuova analisi."
        elif item.state == "error":
            origin += ": nuova analisi non riuscita."
        else:
            origin += "."
    return origin


def radar_view(session, cfg):
    st.subheader("Radar delle novità")
    counts = item_counts(session)
    columns = st.columns(5)
    for column, (label, key) in zip(
        columns,
        [
            ("Arricchiti", "enriched"),
            ("In coda", "new"),
            ("Filtrati", "filtered"),
            ("Errori", "error"),
            ("Biblioteca", "reference"),
        ],
        strict=True,
    ):
        column.metric(label, counts.get(key, 0))
    if cfg.llm_provider == "none" or not cfg.llm_model:
        st.info(
            "LLM non configurato: gli elementi vengono raccolti ma non analizzati. "
            "Imposta LLM_PROVIDER, LLM_MODEL e la chiave nel file .env."
        )
    left, middle, right = st.columns(3)
    days = left.selectbox(
        "Periodo", [1, 3, 7, 14, 30], index=2, format_func=lambda d: f"{d} giorni"
    )
    min_relevance = middle.slider("Rilevanza minima", 0.0, 1.0, 0.0, 0.05)
    kinds = right.multiselect(
        "Tipo", list(KIND_LABELS), format_func=lambda k: KIND_LABELS[k], default=[]
    )
    only_new = st.checkbox("Solo annunci di novità", value=False)
    rows = radar_rows(session, days, min_relevance, kinds or None)
    if only_new:
        rows = [r for r in rows if r[1].novelty in ("announcement", "update")]
    if not rows:
        st.write("Nessun elemento analizzato nel periodo selezionato.")
    documents = text_documents(session, {item.document_id for item, _ in rows})
    for item, enrichment in rows:
        with st.container(border=True):
            st.markdown(f"**{item.title}**")
            st.caption(
                f"{KIND_LABELS.get(item.kind, item.kind)} · {item.source_name} · "
                f"pubblicato {local(item.published_at)} · "
                f"{NOVELTY_LABELS.get(enrichment.novelty, enrichment.novelty)} · "
                f"rilevanza {enrichment.relevance:.2f}"
            )
            st.write(enrichment.summary)
            if enrichment.topics:
                st.caption("Argomenti: " + ", ".join(enrichment.topics))
            if enrichment.entities:
                st.caption(
                    "Entità: "
                    + ", ".join(
                        f"[{e['name']}]({e['url']})" if e.get("url") else e["name"]
                        for e in enrichment.entities[:10]
                    )
                )
            if enrichment.relevance_reason:
                st.caption(f"Perché: {enrichment.relevance_reason}")
            origin = text_origin(item, enrichment, documents.get(item.document_id))
            if origin:
                st.caption(origin)
            has_text = documents.get(item.document_id, (True,))[0]
            if not has_text:
                label = "Dettagli nell'Archivio"
            elif item.kind == "video":
                label = "Leggi la trascrizione"
            else:
                label = "Leggi il testo completo"
            st.button(
                "📄 " + label,
                key=f"open-{item.id}",
                on_click=open_in_archive,
                args=(item.document_id,),
                help="Apre il documento nella pagina Archivio",
            )
            if item.url:
                st.markdown(f"[Apri la fonte]({item.url})")
    st.caption(
        "Riassunti, argomenti e rilevanza sono interpretazioni del modello, non parole della fonte. "
        "Una fonte nuova può parlare di una tecnologia già esistente."
    )


def digest_view(session, cfg):
    st.subheader("Digest settimanali")
    digests = session.scalars(select(Digest).order_by(Digest.week.desc())).all()
    if not digests:
        st.info(
            "Nessun digest ancora generato. Ogni lunedì lo crea scripts/weekly-radar.ps1, "
            "oppure: docker compose exec worker knowledge-rag digest"
        )
        return
    digest = st.selectbox("Settimana", digests, format_func=lambda d: week_title(d.week))
    base = cfg.radar_public_url.rstrip("/")
    events = week_events(session, digest.week)
    sent = session.scalars(
        select(Notification).where(
            Notification.week == digest.week, Notification.channel == "email"
        )
    ).all()
    delivered = [n for n in sent if n.state == "sent"]
    columns = st.columns(3)
    columns[0].metric("Eventi", len(events))
    columns[1].metric("Email inviate", len(delivered))
    columns[2].metric("Generato", local(digest.updated_at))
    for failed in (n for n in sent if n.state == "error"):
        st.warning(f"Email non inviata a un destinatario: {failed.last_error}")
    if base:
        st.markdown(f"[Apri il digest su GitHub]({base}/digests/{digest.week}.md)")
    events_tab, text_tab = st.tabs(["Eventi", "Testo del digest"])
    with events_tab:
        for number, event in enumerate(events, 1):
            explanation = event.explanation or {}
            with st.container(border=True):
                st.markdown(f"**{number}. {event.title}**")
                if explanation.get("one_liner"):
                    st.write(explanation["one_liner"])
                sources = event_sources(session, event)
                weeks = (
                    "dal " + week_title(event.first_week) if event.first_week != digest.week else ""
                )
                st.caption(
                    " · ".join(
                        part
                        for part in (
                            f"{len(sources)} fonti",
                            weeks,
                            "spiegazione mancante" if not explanation.get("what") else "",
                            f"cartella radar/events/{event.slug}",
                        )
                        if part
                    )
                )
                with st.expander("Spiegazione e fonti"):
                    for key, heading in SECTIONS:
                        if explanation.get(key):
                            st.markdown(f"##### {heading}")
                            st.markdown(explanation[key])
                    st.markdown("##### Fonti")
                    st.markdown(
                        "\n".join(f"- {source_line(n, s)}" for n, s in enumerate(sources, 1))
                    )
                    if base:
                        st.markdown(f"[EVENT.md su GitHub]({base}/events/{event.slug}/EVENT.md)")
    with text_tab:
        content = digest.content
        # Links in the file are relative to radar/digests/: point them to GitHub when known.
        if base:
            content = content.replace("](../events/", f"]({base}/events/")
        st.markdown(content)
    st.caption(
        "Rigenerare o inviare: docker compose exec worker knowledge-rag digest --week "
        f"{digest.week} · send-digest --week {digest.week} (ogni destinatario lo riceve una "
        "sola volta, --force per rinviarlo)."
    )


def news(session, cfg):
    st.subheader("Novità")
    channels = session.scalars(select(Channel).order_by(Channel.name)).all()
    channel = st.selectbox(
        "Canale", [None, *channels], format_func=lambda c: c.name if c else "Tutti"
    )
    field = st.radio("Data da filtrare", ["Pubblicazione", "Prima acquisizione"], horizontal=True)
    date_from = st.date_input("Dal", value=datetime.now(ROME).date() - timedelta(days=30))
    date_to = st.date_input("Al", value=datetime.now(ROME).date())
    tag = st.text_input("Argomento/tag esatto (facoltativo)")
    query = (
        select(Video)
        .where(
            (Video.published_at if field == "Pubblicazione" else Video.first_seen_at)
            >= utc_day(date_from),
            (Video.published_at if field == "Pubblicazione" else Video.first_seen_at)
            < utc_day(date_to + timedelta(days=1)),
        )
        .order_by(Video.published_at.desc())
    )
    if channel:
        query = query.where(Video.channel_id == channel.id)
        st.caption(f"Ultima verifica del canale: {local(channel.last_checked_at)}")
    videos = session.scalars(query).all()
    if videos:
        st.dataframe(
            [
                {
                    "Titolo": v.title,
                    "Pubblicato": local(v.published_at),
                    "Acquisito": local(v.first_seen_at),
                    "Stato testo": v.acquisition_status,
                    "URL": v.url,
                    "Errore": v.last_error or "",
                }
                for v in videos
            ],
            hide_index=True,
        )
    documents = session.scalars(
        select(Document).where(Document.enabled.is_(True)).order_by(Document.first_seen_at.desc())
    ).all()
    st.write("Documenti acquisiti")
    for doc in documents:
        if not doc.active_version_id:
            continue
        version = session.get(Version, doc.active_version_id)
        meta = version.metadata_json
        if tag and tag not in meta.get("tags", []):
            continue
        if channel and meta.get("channel_id") != str(channel.id):
            continue
        if field == "Prima acquisizione":
            date = doc.first_seen_at
            date = date.replace(tzinfo=UTC) if date.tzinfo is None else date
        else:
            value = meta.get("published_at")
            if not value:
                # Web/README acquisition is not presented as publication.
                if doc.source_type != "youtube_transcript":
                    continue
                continue
            date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not utc_day(date_from) <= date < utc_day(date_to + timedelta(days=1)):
            continue
        manifest = session.get(Manifest, (version.id, cfg.namespace))
        st.write(
            f"**{doc.title}** · {doc.source_type} · indice: {manifest.state if manifest else 'pending'}"
        )
        st.caption(
            f"Prima acquisizione: {local(doc.first_seen_at)} · Ultima verifica: {local(doc.last_checked_at)}"
        )
    st.caption(
        "Una fonte acquisita oggi può descrivere una tecnologia precedente. La data di acquisizione non è una data di rilascio."
    )


def add_videos_form(cfg, factory):
    with st.expander("Aggiungi video YouTube (link singoli, anche Shorts)"):
        links = st.text_area("Un link per riga", key="add_videos_links")
        whisper = st.checkbox(
            "Trascrivi anche con Whisper sul PC (più lento, testo più leggibile dei "
            "sottotitoli automatici)",
            key="add_videos_whisper",
        )
        if st.button("Aggiungi e trascrivi", disabled=not links.strip()):
            references = [line.strip() for line in links.splitlines() if line.strip()]
            try:
                results = add_videos(factory, cfg, references, whisper=whisper)
            except Exception as exc:  # e.g. YouTube API key missing or quota
                st.error(f"Video non aggiunti: {type(exc).__name__}: {exc}")
                return
            for result in results:
                line = f"{result['id']} · {result['title'] or ''} · {result['outcome']}"
                (st.success if result.get("document_id") else st.warning)(line)
            st.caption(
                "La trascrizione arriva in pochi minuti (Whisper: circa 1/7 della durata). "
                "Il video compare nell'elenco documenti qui sotto e si può interrogare in Chat."
            )


def archive(session, cfg, factory):
    st.subheader("Archivio")
    add_videos_form(cfg, factory)
    uploaded = st.file_uploader(
        "Importa testo o sottotitoli", type=["txt", "md", "srt", "vtt", "json"]
    )
    youtube_id = st.text_input("ID YouTube da associare all’import (facoltativo)")
    if uploaded and st.button("Accoda importazione"):
        if uploaded.size > 5_000_000:
            st.error("Il limite di importazione è 5 MB.")
        else:
            cfg.import_dir.mkdir(parents=True, exist_ok=True)
            suffix = "." + uploaded.name.rsplit(".", 1)[-1].lower()
            name = f"{uuid.uuid4()}{suffix}"
            (cfg.import_dir / name).write_bytes(uploaded.getvalue())
            with factory.begin() as write:
                enqueue(
                    write,
                    "import",
                    {
                        "filename": name,
                        "title": uploaded.name,
                        "source_key": "manual:" + uploaded.name,
                        "youtube_video_id": youtube_id or None,
                    },
                    "import:" + name,
                )
            st.success("Importazione accodata. Il worker acquisirà il documento.")
    doc = selected_document(
        session,
        include_withdrawn=st.checkbox("Mostra anche documenti ritirati"),
        key=ARCHIVE_DOCUMENT,
    )
    if not doc:
        return
    st.code(f"document_id: {doc.id}\nactive_version_id: {doc.active_version_id}")
    if not doc.active_version_id:
        st.info("Metadati conservati; trascrizione non ancora disponibile.")
        if doc.video_id:
            video = session.get(Video, doc.video_id)
            st.write(video.acquisition_status, video.last_error or "")
        return
    versions = session.scalars(
        select(Version).where(Version.document_id == doc.id).order_by(Version.created_at.desc())
    ).all()
    version = st.selectbox(
        "Versione",
        versions,
        format_func=lambda v: (
            f"{local(v.created_at)} · {str(v.id)[:8]} {'(attiva)' if v.id == doc.active_version_id else '(storica)'}"
        ),
    )
    st.caption(f"URL della versione: {version.metadata_json.get('source_url', doc.url)}")
    tabs = st.tabs(["Testo", "Originale", "Correzioni", "Metadati", "Riferimenti"])
    with tabs[0]:
        # Plain text avoids interpreting source HTML/instructions as UI controls; wrapped,
        # in paragraphs (captions are a single block of text).
        st.code(paragraphs(version.corrected_text), language=None, wrap_lines=True)
        st.download_button(
            "Scarica Markdown",
            markdown(session, doc, version),
            file_name=f"{doc.id}-{version.id}.md",
            mime="text/markdown",
        )
    with tabs[1]:
        st.text(version.raw_text)
        segments = session.scalars(
            select(Segment).where(Segment.version_id == version.id).order_by(Segment.position)
        ).all()
        st.dataframe(
            [
                {
                    "Testo": s.raw_text,
                    "Inizio (s)": s.start_seconds,
                    "Durata (s)": s.duration_seconds,
                }
                for s in segments
            ],
            hide_index=True,
        )
    with tabs[2]:
        patches = session.scalars(
            select(Correction).where(Correction.version_id == version.id)
        ).all()
        st.dataframe(
            [
                {"Prima": p.before, "Dopo": p.after, "Motivo": p.reason, "Stato": p.status}
                for p in patches
            ],
            hide_index=True,
        )
        if not patches:
            st.caption("Nessuna correzione applicata.")
    with tabs[3]:
        st.json(version.metadata_json)
        st.code(version.pipeline_version)
    with tabs[4]:
        links = session.scalars(
            select(DocumentLink).where(DocumentLink.source_document_id == doc.id)
        ).all()
        st.dataframe(
            [
                {
                    "URL": item.encountered_url,
                    "Stato": item.status,
                    "Documento": str(item.target_document_id or ""),
                    "Errore": item.last_error or "",
                }
                for item in links
            ],
            hide_index=True,
        )


def _md(text):
    """Source text inside Markdown: no links, emphasis or headings from the source."""
    return re.sub(r"([\\`*_\[\]#<>|])", r"\\\1", str(text or ""))


def _frame(html, height):
    """HTML in an isolated iframe (data: URL, opaque origin): the map shows text written by
    a model and a third-party page (Graphify), which must not reach the app."""
    st.iframe("data:text/html;base64," + base64.b64encode(html.encode()).decode(), height=height)


def vis_html(payload, height=620):
    """Interactive map (vis-network): drag, zoom, hover for details."""
    data = json.dumps({"nodes": payload["nodes"], "edges": payload["edges"]}, ensure_ascii=False)
    data = data.replace("</", "<\\/")  # never close the script tag from the data
    return f"""
<div id="kg" style="height:{height}px;border:1px solid #ddd;border-radius:6px"></div>
<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<script>
const data = {data};
const container = document.getElementById("kg");
if (typeof vis === "undefined") {{
  container.innerText = "Mappa non disponibile: serve la connessione per caricare vis-network.";
}} else {{
  new vis.Network(container, {{
    nodes: new vis.DataSet(data.nodes), edges: new vis.DataSet(data.edges)
  }}, {{
    nodes: {{font: {{size: 13}}, scaling: {{min: 8, max: 40}}, shapeProperties: {{borderRadius: 4}}}},
    edges: {{arrows: {{to: {{enabled: true, scaleFactor: 0.4}}}}, font: {{size: 9, color: "#777"}},
             color: {{color: "#bbb", highlight: "#555"}}, smooth: {{type: "continuous"}},
             scaling: {{min: 1, max: 5}}}},
    physics: {{solver: "forceAtlas2Based", stabilization: {{iterations: 250}}}},
    interaction: {{hover: true, tooltipDelay: 120, navigationButtons: true}}
  }});
}}
</script>"""


def _sources(rows):
    for row in rows:
        at = f" · minuto {row['minuto']}" if row.get("minuto") else ""
        line = f"[{_md(row['fonte'])}]({row['link']}){at}" if row.get("link") else _md(row["fonte"])
        if row.get("citazione"):
            line += f"  \n> {_md(row['citazione'])}"
            if row.get("affidabilita") == "inferred":
                line += " *(dedotto)*"
        st.markdown(line)


def _advice(items):
    for item in items:
        with st.container(border=True):
            st.markdown(
                f"**💡 {_md(item['consiglio'])}**"
                + (f" · {_md(item['area'])}" if item.get("area") else "")
            )
            st.write(item["come"])
            _sources(item["fonti"])


def _node_panel(session, cfg, name):
    detail = kg.node_detail(session, name, load_config(cfg))
    if detail is None:
        st.warning("Nodo non trovato.")
        return
    st.markdown(f"### {_md(detail['nome'])}")
    st.caption(
        f"{detail['tipo']} · area: {detail['area'] or '—'} · area trovata: "
        f"{detail['area_trovata'] or '—'} · {detail['collegamenti']} collegamenti"
    )
    if detail["descrizione"]:
        st.write(detail["descrizione"])
    focus = kg.resolve(session, detail["nome"])
    _frame(vis_html(kg.graph_payload(session, focus=focus.id, depth=1), 380), 400)
    left, right = st.columns(2)
    with left:
        st.markdown("**Relazioni**")
        for relation in detail["relazioni"]:
            with st.expander(f"{relation['relazione']} → {relation['con']} ({relation['tipo']})"):
                _sources(relation["evidenze"])
        if not detail["relazioni"]:
            st.caption("Nessuna relazione.")
    with right:
        st.markdown("**Dove se ne parla**")
        _sources(detail["fonti"])
    if detail["consigli"]:
        st.markdown("**Consigli**")
        _advice(detail["consigli"])
    if detail["segnalazioni"]:
        st.markdown("**Segnalazioni dalle newsletter** (non sono fonti del grafo)")
        for item in detail["segnalazioni"]:
            st.markdown(
                f"- [{_md(item['titolo'])}]({item['link']}) · {_md(item['fonte'])} · {item['data'] or ''}"
            )


def _nothing_in_graph(result):
    """The honest empty answer of the graph, with how much it has read."""
    covered = result["copertura"]
    kinds = ", ".join(f"{kind}: {n}" for kind, n in covered["per_tipo_fonte"].items())
    st.info(
        f"**{result['messaggio']}** Il grafo copre per ora {covered['documenti_estratti']} "
        f"documenti estratti su {covered['documenti_fonti_ufficiali']} delle fonti ufficiali"
        + (f" ({kinds})" if kinds else "")
        + ". L'argomento può comunque essere nelle altre fonti: prova nella Chat."
    )
    if result.get("forse_cercavi"):
        st.caption(
            "Nomi simili ma poco pertinenti (non sono una risposta): "
            + ", ".join(_md(n) for n in result["forse_cercavi"])
        )


def graph_view(session, cfg, factory):
    st.subheader("Grafo della conoscenza")
    st.caption(
        "Costruito dalle fonti ufficiali (canali seguiti, video aggiunti, blog ufficiali, "
        "biblioteca). Ogni nodo e collegamento ha la sua citazione; le newsletter compaiono "
        "solo come segnalazioni. Da terminale: `knowledge-rag graph --help`."
    )
    numbers = kg.stats(session)
    tabs_names = ["Mappa", "Cerca", "Consigli", "Aree", "Percorso", "Confronto Graphify"]
    if not numbers["nodi"]:
        st.info(
            "Il grafo è vuoto. Costruiscilo da terminale, per esempio: "
            "`docker compose exec worker knowledge-rag graph build --youtube <link>` "
            "oppure `--all` (prima `--dry-run` per la stima dei costi)."
        )
        _graphify_tab(cfg)
        return
    cols = st.columns(5)
    for col, (label, key) in zip(
        cols,
        [
            ("Fonti", "documenti_estratti"),
            ("Nodi", "nodi"),
            ("Collegamenti", "collegamenti"),
            ("Consigli", "consigli"),
            ("Aree trovate", "aree_trovate"),
        ],
        strict=True,
    ):
        col.metric(label, numbers[key])
    tabs = st.tabs(tabs_names)
    legend = kg.graph_payload(session, max_nodes=0)["legend"]
    with tabs[0]:
        chosen = st.multiselect("Aree", [title for title, _, _ in legend], placeholder="Tutte")
        types = st.multiselect(
            "Tipi", list(kg.NODE_TYPES), placeholder="Tutti", format_func=str.capitalize
        )
        c1, c2 = st.columns(2)
        advice = c1.checkbox("Mostra i consigli", value=True)
        limit = c2.slider("Nodi al massimo", 20, 600, 250, step=10)
        payload = kg.graph_payload(session, chosen or None, types or None, advice, max_nodes=limit)
        _frame(vis_html(payload), 640)
        st.markdown(
            " ".join(
                f"<span style='color:{color}'>●</span> {_md(title)} ({size})"
                for title, color, size in legend
            )
            + " · <span style='color:#bab0ac'>●</span> senza area · ▭ consiglio",
            unsafe_allow_html=True,
        )
    with tabs[1]:
        question = st.text_input(
            "Problema, implementazione o argomento",
            placeholder="es. come dare memoria a Claude Code nel mio progetto",
        )
        if question:
            chunks = []
            try:
                index = VectorIndex(cfg, Providers(cfg, factory))
                chunks = [
                    uuid.UUID(c["chunk_id"]) for c in retrieve(session, index, question, limit=15)
                ]
            except Exception:
                st.caption("Ricerca semantica non disponibile: uso le parole della domanda.")
            config = kg.with_alias_file(load_config(cfg), cfg)
            result = kg.related(session, question, chunks, config=config)
            if not result["pertinente"]:
                _nothing_in_graph(result)
            elif not result["argomenti"] and not result["consigli"]:
                st.write("Nessun collegamento trovato nel grafo.")
            if result["argomenti"]:
                st.markdown("**Argomenti collegati**")
                st.dataframe(
                    [
                        {
                            "Nome": a["nome"],
                            "Tipo": a["tipo"],
                            "Area": a["area_trovata"] or a["area"],
                            "Collegamenti": a["collegamenti"],
                            "Descrizione": a["descrizione"],
                        }
                        for a in result["argomenti"]
                    ],
                    hide_index=True,
                )
            if result["consigli"]:
                st.markdown("**Consigli**")
                _advice(result["consigli"])
            if result["fonti"]:
                st.markdown("**Video e pagine da guardare**")
                _sources(result["fonti"])
        st.divider()
        kinds = {name: kind for name, kind, _ in kg.node_names(session)}
        picked = st.selectbox(
            "Apri un nodo",
            [None, *kinds],
            format_func=lambda n: "— scegli —" if n is None else f"{n} ({kinds[n]})",
        )
        if picked:
            _node_panel(session, cfg, picked)
    with tabs[2]:
        c1, c2 = st.columns(2)
        text = c1.text_input("Filtra i consigli")
        area = c2.selectbox(
            "Area dichiarata",
            [None, *kg.graph_settings(load_config(cfg))["areas"]],
            format_func=lambda a: a or "Tutte",
        )
        config = kg.with_alias_file(load_config(cfg), cfg)
        result = kg.advice_answer(session, text or None, area, config=config)
        if not result["pertinente"]:
            _nothing_in_graph(result)
        elif result.get("altre_aree"):
            st.info(
                f"{result['messaggio']} Aree: "
                + ", ".join(_md(a) for a in result["altre_aree"])
                + "."
            )
        else:
            st.caption(f"{len(result['consigli'])} consigli")
            _advice(result["consigli"])
    with tabs[3]:
        smallest = kg.graph_settings(load_config(cfg))["min_area_size"]
        st.caption(
            "Aree trovate sui collegamenti (Louvain) e battezzate dal modello, che poi riunisce "
            "in una sola area i gruppi sullo stesso tema specifico (mai oltre la taglia del "
            "gruppo più grande); i gruppi con "
            f"meno di {smallest} nodi non diventano aree (i loro nodi restano senza area). "
            "Ricalcolo: `knowledge-rag graph aree --ricalcola`."
        )
        found_areas = kg.areas(session)
        if not found_areas:
            st.info("Nessuna area trovata: ricalcolale con `knowledge-rag graph aree --ricalcola`.")
        for area in found_areas:
            with st.expander(f"{area['area']} · {area['nodi']} nodi · {area['consigli']} consigli"):
                st.write(area["descrizione"])
                st.caption("Principali: " + ", ".join(area["principali"]))
                detail = kg.area_detail(session, area["area"])
                if detail and detail["fonti"]:
                    _sources(detail["fonti"])
    with tabs[4]:
        names = kg.node_names(session)
        c1, c2 = st.columns(2)
        start = c1.selectbox("Da", names, format_func=lambda n: n[0], key="kg_from")
        end = c2.selectbox(
            "A", names, index=min(1, len(names) - 1), format_func=lambda n: n[0], key="kg_to"
        )
        if start and end and start != end:
            result = kg.path(session, start[0], end[0])
            if not result.get("percorso"):
                st.write(result.get("nota") or "Nessun collegamento tra i due nodi.")
            else:
                for hop in result["percorso"]:
                    st.markdown(f"**{_md(hop['da'])}** —{hop['relazione']}→ **{_md(hop['a'])}**")
                    _sources(hop["evidenza"])
    with tabs[5]:
        _graphify_tab(cfg)


def _graphify_tab(cfg):
    folder = cfg.export_dir.parent / "graphify" / "8-video" / "corpus" / "graphify-out"
    page = folder / "graph.html"
    if not page.exists():
        st.caption("Nessun esperimento Graphify in data/graphify.")
        return
    st.caption(
        "Esperimento del 10/12/2026: Graphify (via Claude Code) sugli 8 video aggiunti a mano. "
        "Serve a confrontare: niente citazioni né minuti, molti nodi isolati."
    )
    report = folder / "GRAPH_REPORT.md"
    if report.exists():
        with st.expander("Report di Graphify"):
            st.text(report.read_text(encoding="utf-8"))
    _frame(page.read_text(encoding="utf-8"), 720)


def chat(session, cfg, factory):
    st.subheader("Chat con fonti")
    channels = session.scalars(select(Channel)).all()
    channel = st.selectbox(
        "Limita al canale", [None, *channels], format_func=lambda c: c.name if c else "Tutti"
    )
    tag = st.text_input("Tag esatto (facoltativo)")
    limit_dates = st.checkbox("Limita per data di pubblicazione")
    date_from = st.date_input("Pubblicato dal") if limit_dates else None
    question = st.chat_input("Come si collegano PostgreSQL e Qdrant?")
    if question:
        provider = Providers(cfg, factory)
        index = VectorIndex(cfg, provider)
        with st.chat_message("user"):
            st.write(question)
        try:
            with st.spinner("Recupero delle evidenze…"):
                citations = retrieve(
                    session,
                    index,
                    question,
                    channel_id=channel.id if channel else None,
                    tag=tag or None,
                    published_after=utc_day(date_from) if date_from else None,
                )
                answer = provider.answer(question, citations)
            with st.chat_message("assistant"):
                st.write(answer)
                for i, citation in enumerate(citations, 1):
                    with st.expander(f"[{i}] {citation['title']}"):
                        st.text(citation["text"])
                        if citation["url"]:
                            st.link_button("Apri fonte", citation["url"])
                        st.code(
                            f"document_id: {citation['document_id']}\nversion_id: {citation['version_id']}\nchunk_id: {citation['chunk_id']}"
                        )
            st.session_state["last_answer"] = (answer, citations)
        except Exception as exc:
            from knowledge_rag.jobs import safe_error

            st.error(safe_error(exc, cfg))
    elif "last_answer" in st.session_state:
        st.write(st.session_state["last_answer"][0])
        st.caption(
            "Risposta precedente. Invia una nuova domanda per verificare le versioni attualmente attive."
        )


def _whisper_enabled(cfg):
    try:
        return whisper_settings(load_config(cfg))["enabled"]
    except Exception:
        return False  # unreadable config.yaml: no Whisper notice, the page still works


def jobs_view(session, factory, cfg):
    st.subheader("Elaborazioni")
    enabled = _whisper_enabled(cfg)
    paused_until = enabled and whisper_paused_until(factory, cfg)
    if paused_until:
        st.info(
            "Whisper in pausa fino al "
            f"{local(paused_until)}: YouTube ha bloccato i download audio. "
            "I job Whisper (anche quelli ritentati) ripartono dopo la pausa."
        )
    elif enabled and whisper_failing(session):
        st.warning(
            "Gli ultimi job Whisper sono tutti falliti: Whisper non sembra funzionare (scheda "
            "video non vista dal container, yt-dlp da aggiornare...). Vedi "
            "`docker compose logs transcriber`. Intanto parte un solo job di prova alla volta, "
            "che non consuma i tentativi dei video."
        )
    elif enabled and whisper_stalled(factory, cfg):
        st.warning(
            "Ci sono job Whisper in attesa da più di un'ora e nessuno è partito: il servizio "
            "transcriber non sembra attivo (COMPOSE_PROFILES=whisper nel file .env, poi "
            "docker compose up -d)."
        )
    for model, label in ((Job, "Job di acquisizione"), (Outbox, "Outbox di indicizzazione")):
        st.write(label)
        items = session.scalars(select(model)).all()
        st.dataframe(
            [
                {
                    "ID": str(item.id),
                    "Stato": item.state,
                    "Tentativi": item.attempts,
                    "Ultimo errore": item.last_error or "",
                }
                for item in items
            ],
            hide_index=True,
        )
        retryable = [item for item in items if item.state in ("failed", "retry", "done")]
        if retryable:
            value = st.selectbox(
                "Elemento da ritentare",
                retryable,
                format_func=lambda item: f"{item.id} · {item.state}",
                key=label,
            )
            if st.button("Ritenta", key="retry" + label):
                try:
                    with factory.begin() as write:
                        if model is Job:
                            retry_job(write, value.id)
                        else:
                            item = write.get(Outbox, value.id, with_for_update=True)
                            item.state, item.attempts, item.next_attempt_at = "pending", 0, now()
                except ValueError as exc:
                    st.error(str(exc))  # e.g. still running, or another job for the video
                else:
                    st.rerun()


def configuration(session, cfg):
    st.subheader("Configurazione")
    st.caption("Canali e glossario sono in config.yaml. Le chiavi restano nel file locale .env.")
    value = st.text_area(
        "config.yaml",
        yaml.safe_dump(load_config(cfg), allow_unicode=True, sort_keys=False),
        height=320,
    )
    if st.button("Salva configurazione canali"):
        try:
            parsed = yaml.safe_load(value)
            if not isinstance(parsed, dict) or not isinstance(parsed.get("channels", []), list):
                raise ValueError("Configurazione non valida")
            cfg.config_file.write_text(
                yaml.safe_dump(parsed, allow_unicode=True, sort_keys=False), encoding="utf-8"
            )
            st.success("Salvata. Premi Aggiorna fonti per avviare un aggiornamento.")
        except (ValueError, yaml.YAMLError, OSError) as exc:
            st.error(str(exc))
    st.write(f"Embedding: {cfg.embedding_provider} · Namespace: {cfg.namespace}")
    st.write(
        f"LLM: {cfg.llm_provider} · modello: {cfg.llm_model or '—'} · "
        f"limite chiamate/giorno: {cfg.max_paid_calls_per_day or 'nessuno'}"
    )
    spent = month_spend(session)
    budget = cfg.monthly_budget_eur
    st.metric("Spesa del mese (stima prudente)", f"{spent:.4f} €", help=f"Tetto: {budget:.2f} €")
    if budget:
        st.progress(min(1.0, spent / budget), text=f"{spent:.2f} € di {budget:.2f} €")
    calls = session.scalars(
        select(ProviderCall).order_by(ProviderCall.created_at.desc()).limit(100)
    ).all()
    st.dataframe(
        [
            {
                "Tipo": c.kind,
                "Modello": c.model,
                "Stato": c.state,
                "Data": local(c.created_at),
                "Scopo": c.purpose or "",
                "Costo €": round(c.cost_eur or 0, 5),
                "Uso dichiarato dal provider": str(c.usage or {}),
            }
            for c in calls
        ],
        hide_index=True,
    )
    st.caption(
        "Il costo usa i token dichiarati dal provider e i prezzi in config.yaml (1 USD contato come "
        "1 EUR per prudenza). Le chiamate fallite con esito incerto restano conteggiate alla stima."
    )


BADGE_COLORS = {
    "critica": "red",
    "alta": "orange",
    "media": "blue",
    "bassa": "gray",
    "in corso": "violet",
    "aperto": "orange",
    "chiuso": "green",
    "problema": "red",
    "miglioramento": "blue",
    "step": "green",
}


def _badges(item):
    return " ".join(
        f":{BADGE_COLORS[item[field]]}-badge[{label}: {item[field]}]"
        for field, label in (
            ("stato", "Stato"),
            ("priorita", "Priorità"),
            ("difficolta", "Difficoltà"),
            ("tipo", "Tipo"),
        )
    )


def _day(value):
    return value.strftime("%d/%m/%Y") if value else "—"


def _item_form(key, item, path, items):
    """Edit form for one entry (or a new one). Returns True when the file was saved."""
    with st.form(key):
        titolo = st.text_input("Titolo", item.get("titolo", ""))
        left, middle, right, last = st.columns(4)
        tipo = left.selectbox("Tipo", backlog.TYPES, backlog.TYPES.index(item["tipo"]))
        stato = middle.selectbox("Stato", backlog.STATES, backlog.STATES.index(item["stato"]))
        priorita = right.selectbox(
            "Priorità", backlog.PRIORITIES, backlog.PRIORITIES.index(item["priorita"])
        )
        difficolta = last.selectbox(
            "Difficoltà", backlog.DIFFICULTIES, backlog.DIFFICULTIES.index(item["difficolta"])
        )
        start, end = st.columns(2)
        data_inizio = start.date_input(
            "Data di inizio", item.get("data_inizio"), format="DD/MM/YYYY"
        )
        data_chiusura = end.date_input(
            "Data di chiusura", item.get("data_chiusura"), format="DD/MM/YYYY"
        )
        st.caption("Passando a «in corso» o «chiuso» le date vuote vengono compilate con oggi.")
        descrizione = st.text_area(
            "Descrizione: cosa bisogna fare, in dettaglio (Markdown)",
            item.get("descrizione", ""),
            height=220,
        )
        note = st.text_area("Note / avanzamento", item.get("note", ""), height=100)
        if not st.form_submit_button("Salva"):
            return False
    updated = {
        **item,
        "titolo": titolo,
        "tipo": tipo,
        "priorita": priorita,
        "difficolta": difficolta,
        "data_inizio": data_inizio,
        "data_chiusura": data_chiusura,
        "descrizione": descrizione,
        "note": note,
    }
    if stato != item["stato"]:
        updated = backlog.apply_state(updated, stato)
    others = [i for i in items if i["id"] != item["id"]]
    try:
        backlog.save(path, sorted([*others, updated], key=lambda i: i["id"]))
    except (backlog.BacklogError, OSError) as exc:
        st.error(str(exc))
        return False
    st.success(f"{updated['id']} salvato in {path}")
    return True


def backlog_view(cfg):
    st.subheader("Problematiche e miglioramenti")
    path = cfg.backlog_file
    st.caption(
        f"Salvato in `{path}`, che è nel repository: dopo `git pull` lo stato è lo stesso su ogni "
        "computer, e un agente può leggerlo («leggi docs/backlog.yaml e dimmi cosa manca»)."
    )
    try:
        items = backlog.load(path)
    except (backlog.BacklogError, yaml.YAMLError) as exc:
        st.error(f"File non valido, correggilo a mano prima di modificarlo da qui: {exc}")
        return
    count = backlog.counts(items)
    columns = st.columns(3)
    for column, state in zip(columns, backlog.STATES, strict=True):
        column.metric(state.capitalize(), count[state])

    with st.expander("➕ Nuova voce"):
        new = {
            "id": backlog.next_id(items),
            "tipo": "miglioramento",
            "stato": "aperto",
            "priorita": "media",
            "difficolta": "media",
        }
        if _item_form("backlog-new", new, path, items):
            st.rerun()

    left, middle, right = st.columns(3)
    states = left.multiselect("Stato", backlog.STATES, ["in corso", "aperto"])
    priorities = middle.multiselect("Priorità", backlog.PRIORITIES, list(backlog.PRIORITIES))
    types = right.multiselect("Tipo", backlog.TYPES, list(backlog.TYPES))
    shown = sorted(
        (
            i
            for i in items
            if i["stato"] in states and i["priorita"] in priorities and i["tipo"] in types
        ),
        key=backlog.sort_key,
    )
    if not shown:
        st.write("Nessuna voce con questi filtri.")
    for item in shown:
        with st.container(border=True):
            st.markdown(f"**{item['id']} · {item['titolo']}**")
            st.markdown(_badges(item))
            st.caption(
                f"Inizio: {_day(item['data_inizio'])} · Chiusura: {_day(item['data_chiusura'])}"
            )
            with st.expander("Dettagli e modifica"):
                st.markdown(item["descrizione"] or "_Nessuna descrizione._")
                if item["note"]:
                    st.markdown("**Note**")
                    st.markdown(item["note"])
                st.divider()
                if _item_form(f"backlog-{item['id']}", item, path, items):
                    st.rerun()


# ---------------------------------------------------------------------------- design
DESIGN_PDF = "design_pdf"  # (week, HTML fingerprint, PDF bytes) of the last test PDF


@st.cache_data(ttl=600, max_entries=8, show_spinner=False)
def _report_html(week, digest_updated_at, _factory, _cfg):
    """The week's report HTML. Cached per week and digest version: a regenerated digest gets
    a new entry; "Ricarica anteprima" clears the cache for newer explanations or sources."""
    with _factory() as session:
        return render_report_html(report_data(session, _cfg, load_config(_cfg), week))


def design_view(session, cfg, factory):
    st.subheader("Design")
    (pdf_tab,) = st.tabs(["PDF"])
    with pdf_tab:
        _design_pdf(session, cfg, factory)


def _design_pdf(session, cfg, factory):
    digests = session.scalars(select(Digest).order_by(Digest.week.desc())).all()
    if not digests:
        st.info(
            "Nessun digest ancora generato: il report PDF si costruisce dal digest della "
            "settimana (docker compose exec worker knowledge-rag digest)."
        )
        return
    versions = {d.week: d.updated_at for d in digests}
    week = st.selectbox("Settimana", list(versions), format_func=week_title, key="design_week")
    st.caption(
        "Anteprima del report come nel PDF (pagine A4, una fascia grigia a ogni salto di "
        "pagina). Attiva «Seleziona elemento» nella barra in basso, clicca una parte del "
        "report (Alt+clic per il contenitore), scrivi la nota e salvala. «Copia istruzioni» "
        "copia il testo da incollare in chat all'agente che modifica il modello del report. "
        "Le note restano solo nell'anteprima: «Esporta note» le salva in un file JSON, "
        "«Importa note» le riprende."
    )
    columns = st.columns([1, 1, 3])
    if columns[0].button("Ricarica anteprima", key="design-reload"):
        _report_html.clear()
        st.session_state.pop(DESIGN_PDF, None)  # it may show the data before the reload
    generate = columns[1].button("Genera PDF di prova", key="design-pdf", type="primary")
    try:
        with st.spinner("Preparo l'anteprima…"):
            html = _report_html(week, str(versions[week]), factory, cfg)
    except ValueError as error:
        st.error(f"Report non disponibile per {week_title(week)}: {error}")
        return
    except Exception as error:  # shown to the user, the page stays usable
        st.error(f"Anteprima non riuscita: {type(error).__name__}: {error}")
        return
    # The PDF is offered only while it matches the preview: same week and same HTML (a
    # regenerated digest or newer explanations change it).
    fingerprint = hashlib.sha256(html.encode()).hexdigest()
    if generate:
        try:
            with st.spinner("Genero il PDF…"):
                st.session_state[DESIGN_PDF] = (week, fingerprint, render_pdf(html))
        except Exception as error:  # WeasyPrint or its system libraries
            st.session_state.pop(DESIGN_PDF, None)
            st.error(f"PDF non generato: {type(error).__name__}: {error}")
    saved = st.session_state.get(DESIGN_PDF)
    if saved and saved[:2] == (week, fingerprint):
        columns[2].download_button(
            "Scarica il PDF di prova",
            saved[2],
            file_name=f"Radar-{week}.pdf",
            mime="application/pdf",
            key="design-download",
            on_click="ignore",
        )
    _frame(annotated_report_html(html, week), 1200)


if __name__ == "__main__":
    main()
