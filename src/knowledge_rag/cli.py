import json
import uuid
from datetime import UTC, timedelta
from pathlib import Path

import typer
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from knowledge_rag.config import settings
from knowledge_rag.db import session_factory
from knowledge_rag.events import ROME, parse_week, previous_week
from knowledge_rag.export import export_all
from knowledge_rag.ingestion.manual import read_manual
from knowledge_rag.jobs import (
    RETRY_STATUSES,
    add_videos,
    busy_transcript_videos,
    enqueue_sync,
    import_data,
    load_config,
    load_demo,
    next_retry_at,
    reconcile,
    retry_job,
    retry_settings,
    retry_transcripts,
    transcriber,
    withdrawn_video,
    worker,
)
from knowledge_rag.models import Job, Outbox, Video, now
from knowledge_rag.providers import Providers, month_spend, spend_since
from knowledge_rag.radar import enrich_pending, import_library, item_counts, radar_rows, reset_items
from knowledge_rag.report import render_pdf, render_report_html, report_data
from knowledge_rag.retrieval import retrieve
from knowledge_rag.storage import withdraw_document
from knowledge_rag.vectors import VectorIndex
from knowledge_rag.weekly import build_week, export_radar, send_digest, week_events

app = typer.Typer(no_args_is_help=True)


def services():
    cfg = settings()
    factory = session_factory()
    return cfg, factory, VectorIndex(cfg, Providers(cfg, factory))


@app.command()
def migrate():
    """Apply committed PostgreSQL schema migrations."""
    command.upgrade(Config("alembic.ini"), "head")


@app.command()
def demo():
    """Idempotently load three clearly synthetic documents; no external requests."""
    load_demo(session_factory(), settings())
    typer.echo("Demo caricata. Il worker aggiornerà Qdrant e gli export.")


@app.command("import")
def import_file(path: Path, source_key: str | None = None, youtube_video_id: str | None = None):
    """Import TXT/MD/SRT/VTT or a structured JSON document."""
    data = read_manual(path, source_key=source_key, video_id=youtube_video_id)
    doc_id, version_id = import_data(session_factory(), settings(), data)
    typer.echo(f"document_id={doc_id}\nversion_id={version_id}")


@app.command()
def sync():
    """Queue a channel refresh, deduplicated within the current sync interval."""
    with session_factory().begin() as session:
        job = enqueue_sync(session, settings())
        typer.echo(f"job_id={job.id} state={job.state}")


@app.command("add-video")
def add_video(
    references: list[str],
    whisper: bool = typer.Option(
        False, help="Trascrivi anche con Whisper: testo migliore dei sottotitoli automatici"
    ),
):
    """Add single YouTube videos by URL or id (also Shorts) and queue their transcription."""
    cfg = settings()
    for result in add_videos(session_factory(), cfg, references, whisper=whisper):
        title = f": {result['title']}" if result["title"] else ""
        typer.echo(f"{result['id']} {result['outcome']}{title}")
        if result.get("document_id"):
            typer.echo(f"    testo: {cfg.export_dir / (result['document_id'] + '.md')}")
    typer.echo('Stato: knowledge-rag transcripts · domande: knowledge-rag ask "..."')


graph_app = typer.Typer(
    help="Grafo di conoscenza delle fonti ufficiali: costruzione e interrogazione (JSON)."
)
app.add_typer(graph_app, name="graph")


def _echo_json(value):
    typer.echo(json.dumps(value, ensure_ascii=False, indent=1, default=str))


@graph_app.command("build")
def graph_build(
    youtube: list[str] = typer.Option(None, help="Link o ID di video YouTube"),
    document: list[str] = typer.Option(None, help="document_id"),
    all_sources: bool = typer.Option(False, "--all", help="Tutte le fonti ufficiali"),
    tipo: list[str] = typer.Option(
        None, help="Solo questo tipo di fonte: video, blog, pagina, biblioteca (ripetibile)"
    ),
    limit: int = typer.Option(
        0, help="Al massimo N documenti da estrarre (già estratti e saltati non contano)"
    ),
    max_chars: int = typer.Option(0, help="Salta i documenti con più caratteri (0 = nessuno)"),
    min_chars: int = typer.Option(0, help="Salta i documenti con meno caratteri (0 = nessuno)"),
    force: bool = typer.Option(False, help="Rifà anche i documenti già estratti"),
    dry_run: bool = typer.Option(
        False, help="Stima documenti, chiamate e caratteri con gli stessi filtri, senza modello"
    ),
    paralleli: int = typer.Option(
        1, min=1, max=10, help="Documenti chiesti al modello in parallelo (1 = uno alla volta)"
    ),
    areas: bool = typer.Option(True, help="Ricalcola le aree alla fine"),
):
    """Extract entities, relations and advice (with quotes) from the official sources.

    Same order and filters as pro-export: videos, then blogs and pages, the library last; the
    newest first in each kind."""
    from knowledge_rag.kgraph import build_graph, compute_areas, estimate_build

    cfg, factory, config, ids = _scope(youtube, document, all_sources, tipo)
    filters = {"force": force, "limit": limit, "max_chars": max_chars, "min_chars": min_chars}
    if dry_run:
        _echo_json(estimate_build(factory, config, ids, **filters))
        return
    providers = Providers(cfg, factory)
    if not providers.llm_enabled:
        raise typer.BadParameter("Serve un LLM configurato (LLM_PROVIDER, LLM_MODEL)")

    def report(value):
        if isinstance(value, str):
            typer.echo(value)
        else:
            _echo_json(value)

    result = build_graph(
        factory, providers, config, ids, workers=paralleli, report=report, **filters
    )
    # The areas change only when something new entered the graph.
    if areas and result["documenti_estratti"]:
        # The area names are "graph" calls too: measured from here, after the extraction.
        started = now()
        result["aree_trovate"] = compute_areas(factory, providers, config)
        with factory() as session:
            result["spesa_aree_eur"] = round(spend_since(session, started, "graph"), 6)
    _echo_json(result)


def _scope(youtube, document, all_sources, kinds=None):
    """Documents of the graph scope in the export order (videos, blogs, pages, library)."""
    from knowledge_rag.ingestion.youtube import parse_video_id
    from knowledge_rag.kgraph import (
        SOURCE_KINDS,
        export_order,
        graph_settings,
        scope_documents,
        with_alias_file,
    )

    if not (youtube or document or all_sources):
        raise typer.BadParameter("Indica --youtube, --document oppure --all")
    unknown = [k for k in kinds or [] if k not in SOURCE_KINDS]
    if unknown:
        raise typer.BadParameter(
            f"Tipo sconosciuto: {', '.join(unknown)} (ammessi: {', '.join(SOURCE_KINDS)})"
        )
    cfg, factory = settings(), session_factory()
    config = with_alias_file(load_config(cfg), cfg)
    with factory() as session:
        documents = scope_documents(
            session,
            graph_settings(config),
            document_ids=[uuid.UUID(d) for d in document or []] or None,
            youtube_ids=[parse_video_id(v) for v in youtube or []] or None,
            kinds=kinds or None,
        )
        ids = [d.id for d in export_order(session, documents)]
    return cfg, factory, config, ids


@graph_app.command("pro-export")
def graph_pro_export(
    youtube: list[str] = typer.Option(None, help="Link o ID di video YouTube"),
    document: list[str] = typer.Option(None, help="document_id"),
    all_sources: bool = typer.Option(False, "--all", help="Tutte le fonti ufficiali"),
    tipo: list[str] = typer.Option(
        None, help="Solo questo tipo di fonte: video, blog, pagina, biblioteca (ripetibile)"
    ),
    limit: int = typer.Option(
        0, help="Al massimo N documenti da estrarre (già estratti e già in coda non contano)"
    ),
    max_chars: int = typer.Option(0, help="Salta i documenti con più caratteri (0 = nessuno)"),
    min_chars: int = typer.Option(0, help="Salta i documenti con meno caratteri (0 = nessuno)"),
    force: bool = typer.Option(False, help="Anche i documenti già estratti"),
):
    """Write the extraction tasks to data/graph_pro/tasks, for scripts/graph_pro.py (plan Pro).

    Order: videos, then blogs and pages, the library last; the newest first in each kind."""
    from knowledge_rag.kgraph import export_tasks

    cfg, factory, config, ids = _scope(youtube, document, all_sources, tipo)
    _echo_json(
        export_tasks(
            factory,
            config,
            cfg.export_dir.parent / "graph_pro",
            ids,
            force,
            limit=limit,
            max_chars=max_chars,
            min_chars=min_chars,
        )
    )


@graph_app.command("pro-import")
def graph_pro_import(
    nomi: bool = typer.Option(True, help="Battezza le aree con il modello API (pochi centesimi)"),
):
    """Store the answers of scripts/graph_pro.py (same quote check as the API), then the areas."""
    from knowledge_rag.kgraph import compute_areas, import_results, with_alias_file

    cfg, factory = settings(), session_factory()
    config = with_alias_file(load_config(cfg), cfg)
    _echo_json(
        import_results(factory, config, cfg.export_dir.parent / "graph_pro", "claude-plan:sonnet")
    )
    providers = Providers(cfg, factory)
    named = nomi and providers.llm_enabled
    typer.echo(f"Aree trovate: {compute_areas(factory, providers, config, name=named)}")


@graph_app.command("togli-demo")
def graph_drop_demo():
    """Remove from the graph the extractions of the synthetic demo documents (demo:...)."""
    from knowledge_rag.kgraph import drop_demo_extractions

    with session_factory().begin() as session:
        typer.echo(f"Estrazioni demo tolte dal grafo: {drop_demo_extractions(session)}")


@graph_app.command("unisci")
def graph_merge(nome: str, in_: str = typer.Argument(..., metavar="IN")):
    """Merge node NOME into IN (e.g. "Cloud Code" "Claude Code"); remembered for rebuilds."""
    from knowledge_rag.kgraph import merge_nodes, save_alias

    cfg, factory = settings(), session_factory()
    with factory.begin() as session:
        result = merge_nodes(session, nome, in_)
    if "errore" not in result:
        save_alias(cfg, result["in"], result["unito"])
    _echo_json(result)


@graph_app.command("doppioni")
def graph_duplicates():
    """Pairs of nodes that may be the same thing, with the command to merge them."""
    from knowledge_rag.kgraph import duplicates

    with session_factory()() as session:
        _echo_json(duplicates(session))


@graph_app.command("aree")
def graph_areas(ricalcola: bool = typer.Option(False, help="Ricalcola e rinomina le aree")):
    """Areas of the graph (found on the links, named by the model)."""
    from knowledge_rag.kgraph import areas, compute_areas

    cfg, factory = settings(), session_factory()
    if ricalcola:
        compute_areas(factory, Providers(cfg, factory), load_config(cfg))
    with factory() as session:
        _echo_json(areas(session))


@graph_app.command("cerca")
def graph_search(domanda: str, limite: int = 12):
    """What the graph knows about a problem: topics, advice and sources with the minute."""
    from knowledge_rag.kgraph import related, with_alias_file

    cfg, factory, index = services()
    config = with_alias_file(load_config(cfg), cfg)
    with factory() as session:
        try:
            chunks = [uuid.UUID(c["chunk_id"]) for c in retrieve(session, index, domanda, limit=15)]
        except Exception:  # no Qdrant or embeddings: words of the question only
            chunks = []
        _echo_json(related(session, domanda, chunks, limit=limite, config=config))


@graph_app.command("nodo")
def graph_node(nome: str):
    """A node with relations, advice, sources (quote + minute) and newsletter signals."""
    from knowledge_rag.kgraph import node_detail

    cfg = settings()
    with session_factory()() as session:
        _echo_json(
            node_detail(session, nome, load_config(cfg)) or {"errore": f"nodo non trovato: {nome}"}
        )


@graph_app.command("percorso")
def graph_path(da: str, a: str, max_passaggi: int = 5):
    """Shortest chain of relations between two nodes, with the evidence of each step."""
    from knowledge_rag.kgraph import path

    with session_factory()() as session:
        _echo_json(path(session, da, a, max_hops=max_passaggi))


@graph_app.command("area")
def graph_area(nome: str):
    """One area: main topics, advice and sources."""
    from knowledge_rag.kgraph import area_detail

    with session_factory()() as session:
        _echo_json(area_detail(session, nome) or {"errore": f"area non trovata: {nome}"})


@graph_app.command("consigli")
def graph_advice(testo: str = typer.Option(None), area: str = typer.Option(None)):
    """Practical advice extracted from the sources, with quote and minute."""
    from knowledge_rag.kgraph import advice_answer, with_alias_file

    cfg = settings()
    config = with_alias_file(load_config(cfg), cfg)
    with session_factory()() as session:
        _echo_json(advice_answer(session, testo, area, config=config))


@graph_app.command("stato")
def graph_stats():
    from knowledge_rag.kgraph import stats

    with session_factory()() as session:
        _echo_json(stats(session))


@app.command("worker")
def run_worker(once: bool = False):
    """Run restartable jobs and transactional indexing outbox."""
    cfg, factory, index = services()
    worker(factory, cfg, index, once=once)


@app.command("scheduler")
def run_scheduler(once: bool = False):
    """Enqueue the periodic work (channel sync); the worker runs it. `--once` for a cron job."""
    from knowledge_rag.jobs import scheduler

    cfg, factory, _ = services()
    scheduler(factory, cfg, once=once)


@app.command("mcp")
def run_mcp(
    stdio: bool = typer.Option(False, "--stdio", help="Parla su stdin/stdout invece che in HTTP"),
    host: str = typer.Option("127.0.0.1", help="Indirizzo HTTP (nel container: 0.0.0.0)"),
    port: int = typer.Option(8765),
):
    """MCP server (read-only): search, documents and the knowledge graph for Claude Code."""
    from knowledge_rag.mcp_server import build_server

    cfg, factory, index = services()
    server = build_server(factory, cfg, index, load_config(cfg), host=host, port=port)
    server.run("stdio" if stdio else "streamable-http")


@app.command()
def export():
    """Regenerate active Markdown exports from canonical data."""
    with session_factory()() as session:
        export_all(session, settings().export_dir)


@app.command("reconcile")
def reconcile_indexes():
    """Repair missing points and retire inactive-version projections."""
    cfg, factory, index = services()
    reconcile(factory, cfg, index)
    typer.echo("Eventi di riparazione accodati.")


@app.command()
def withdraw(document_id: str):
    """Withdraw a document while preserving history and other sources' evidence."""
    with session_factory().begin() as session:
        withdraw_document(session, uuid.UUID(document_id), settings())


@app.command()
def retry(job_id: str):
    """Explicitly retry a failed, blocked, or completed acquisition job."""
    try:
        with session_factory().begin() as session:
            retry_job(session, uuid.UUID(job_id))
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("retry-index")
def retry_index(event_id: str):
    with session_factory().begin() as session:
        event = session.get(Outbox, uuid.UUID(event_id), with_for_update=True)
        if event is None:
            raise typer.BadParameter("Unknown event")
        event.state, event.attempts, event.next_attempt_at = "pending", 0, now()


@app.command()
def ask(question: str):
    """Retrieve active canonical passages and, optionally, generate a cited answer."""
    _, factory, index = services()
    with factory() as session:
        citations = retrieve(session, index, question)
    typer.echo(index.provider.answer(question, citations))
    for i, citation in enumerate(citations, 1):
        typer.echo(
            f"[{i}] {citation['title']} — {citation['url']}\n"
            f"document_id={citation['document_id']} version_id={citation['version_id']}"
        )


@app.command()
def library():
    """Import/refresh the personal library folder now (no paid calls)."""
    result = import_library(session_factory(), settings(), load_config(settings()))
    typer.echo(
        f"Importati/verificati: {result['imported']} · PDF invariati: {result['unchanged']}"
        f" · ignorati: {result['skipped']}"
    )


@app.command()
def enrich(limit: int = 20):
    """Enrich up to LIMIT new items now, within the configured budget."""
    cfg, factory, index = services()
    result = enrich_pending(factory, cfg, index.provider, load_config(cfg), limit=limit)
    typer.echo(
        f"Arricchiti: {result['enriched']}"
        + (f" · fermato: {result['stopped']}" if result["stopped"] else "")
    )


@app.command("reset-items")
def reset_items_command():
    """Re-queue filtered/errored items, e.g. after changing interests in config.yaml."""
    with session_factory().begin() as session:
        typer.echo(f"Rimessi in coda: {reset_items(session)}")


@app.command()
def costs():
    """Show this month's estimated spend against the budget."""
    cfg = settings()
    with session_factory()() as session:
        spent = month_spend(session)
    typer.echo(
        f"Spesa del mese (stima prudente): {spent:.4f} EUR su {cfg.monthly_budget_eur:.2f} EUR"
    )


@app.command()
def radar(days: int = 7, min_relevance: float = 0.0):
    """Print the period's enriched items, most relevant first."""
    with session_factory()() as session:
        counts = item_counts(session)
        typer.echo("Stato elementi: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        for item, enrichment in radar_rows(session, days, min_relevance):
            typer.echo(
                f"\n[{enrichment.relevance:.2f}] {item.title} — {item.source_name}\n"
                f"  {enrichment.summary}\n  {item.url}"
            )


def _week(week):
    if week is None:
        return previous_week()
    parse_week(week)  # validates the format
    return week


@app.command()
def digest(
    week: str = typer.Option(None, help="Settimana ISO, es. 2026-W49 (default: la precedente)"),
    enrich_first: bool = typer.Option(True, help="Analizza prima gli elementi ancora in coda"),
):
    """Build the weekly digest: events, explanations and Markdown files in RADAR_DIR."""
    cfg, factory, index = services()
    config, week = load_config(cfg), _week(week)
    if enrich_first:
        total = 0
        while True:
            result = enrich_pending(factory, cfg, index.provider, config, limit=50)
            total += result["enriched"]
            if result["stopped"] or not result["enriched"]:
                break
        typer.echo(f"Analizzati prima del digest: {total}")
    report = build_week(factory, cfg, index.provider, config, week)
    typer.echo(
        f"{week}: eventi {report['events']} · spiegati {report['explained']} · "
        f"errori {report['errors']}"
        + (f" · fermato: {report['stopped']}" if report["stopped"] else "")
    )
    typer.echo(f"File: {cfg.radar_dir}/digests/{week}.md")


@app.command("send-digest")
def send_digest_command(
    week: str = typer.Option(None, help="Settimana ISO (default: la precedente)"),
    force: bool = typer.Option(False, help="Rinvia anche a chi l'ha già ricevuto"),
):
    """E-mail the weekly digest (SMTP settings in .env); each recipient gets it once."""
    cfg = settings()
    try:
        config = load_config(cfg)
    except Exception as exc:  # a broken config.yaml must not stop the Monday e-mail
        config = None
        typer.echo(
            f"Attenzione: config.yaml non leggibile, invio l'email senza PDF "
            f"({type(exc).__name__}: {exc})",
            err=True,
        )
    result = send_digest(session_factory(), cfg, _week(week), force=force, config=config)
    typer.echo(f"Inviati: {result['sent']} · già inviati: {result['skipped']}")
    if result.get("pdf_error"):
        typer.echo(f"Attenzione: email inviata senza PDF ({result['pdf_error']})", err=True)


@app.command()
def events(week: str = typer.Option(None, help="Settimana ISO (default: la precedente)")):
    """List the week's events in digest order."""
    week = _week(week)
    with session_factory()() as session:
        for number, event in enumerate(week_events(session, week), 1):
            one_liner = (event.explanation or {}).get("one_liner", "")
            typer.echo(f"{number}. [{event.state}] {event.title} ({event.slug})\n   {one_liner}")


@app.command("export-radar")
def export_radar_command():
    """Rewrite RADAR_DIR Markdown files from the database (no paid calls)."""
    cfg = settings()
    with session_factory()() as session:
        export_radar(session, cfg.radar_dir)
    typer.echo(f"Radar esportato in {cfg.radar_dir}")


@app.command()
def report(
    week: str = typer.Option(None, help="Settimana ISO, es. 2026-W50 (default: la precedente)"),
    out: Path = typer.Option(
        Path("/app/data/reports"), help="Cartella di destinazione (data/ è fuori da git)"
    ),
):
    """Write the weekly report as HTML and PDF from the database (no e-mail, no paid calls)."""
    cfg, week = settings(), _week(week)
    with session_factory()() as session:
        data = report_data(session, cfg, load_config(cfg), week)
    html = render_report_html(data)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{week}.html").write_text(html, encoding="utf-8", newline="\n")
    (out / f"{week}.pdf").write_bytes(render_pdf(html))
    typer.echo(f"Report {week}: {out / f'{week}.html'} · {out / f'{week}.pdf'}")


@app.command("email-preview")
def email_preview(
    week: str = typer.Option(None, help="Settimana ISO, es. 2026-W50 (default: la precedente)"),
    out: Path = typer.Option(
        Path("/app/data/reports"), help="Cartella di destinazione (data/ è fuori da git)"
    ),
    with_pdf: bool = typer.Option(
        False, "--with-pdf", help="Allega il PDF anche se report.email_pdf è false"
    ),
):
    """Write the digest e-mail (HTML, text, PDF attachment) to files: nothing is sent."""
    from knowledge_rag.report_email import compose, report_settings

    cfg, week = settings(), _week(week)
    config = load_config(cfg)
    attach = with_pdf or report_settings(config)["email_pdf"]
    with session_factory()() as session:
        mail = compose(session, cfg, config, week, with_pdf=attach)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for suffix, content in (("email.html", mail["html"]), ("email.txt", mail["text"])):
        path = out / f"{week}-{suffix}"
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    for filename, data, _ in mail["attachments"]:
        path = out / filename
        path.write_bytes(data)
        written.append(path)
    typer.echo(f"Oggetto: {mail['subject']}")
    for path in written:
        typer.echo(f"File: {path} ({path.stat().st_size} byte)")
    if mail["pages"]:
        typer.echo(f"PDF allegato: {mail['pages']} pagine")
    if mail["pdf_error"]:
        typer.echo(f"PDF non generato: {mail['pdf_error']}", err=True)


@app.command("transcriber")
def run_transcriber(once: bool = False):
    """Run only Whisper jobs (optional GPU service, see compose profile 'whisper')."""
    transcriber(session_factory(), settings(), once=once)


def _utc(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)  # SQLite returns naive


@app.command()
def transcripts(retry_now: bool = typer.Option(False, help="Accoda subito i riprovi dovuti")):
    """YouTube transcripts: videos per state, retries due and Whisper jobs."""
    cfg, factory = settings(), session_factory()
    if retry_now:
        queued = retry_transcripts(factory, cfg, load_config(cfg))
        typer.echo(f"Riprovi accodati: {queued['retry']} · Whisper in coda: {queued['whisper']}")
        if queued["paused_until"]:
            until = queued["paused_until"].astimezone(ROME).strftime("%d/%m %H:%M")
            typer.echo(f"Pausa dopo un blocco di YouTube fino al {until}: riprovi rimandati.")
    with factory() as session:
        for state, count in session.execute(
            select(Video.acquisition_status, func.count()).group_by(Video.acquisition_status)
        ):
            typer.echo(f"video {state}: {count}")
        spec = retry_settings(load_config(cfg))
        # As in retry_transcripts: not a withdrawn video, nor one whose job is already open.
        waiting = [
            Video.acquisition_status.in_(RETRY_STATUSES),
            ~withdrawn_video(),
            Video.id.not_in(busy_transcript_videos(session)),
            # Only a first request with retries off; never past the limit with them on.
            Video.transcript_attempts == 0
            if not spec["enabled"]
            else Video.transcript_attempts < spec["max_attempts"],
        ]
        times = [
            _utc(due)
            for due in session.scalars(select(func.min(Video.next_retry_at)).where(*waiting))
            if due is not None
        ]
        if spec["enabled"]:
            # Left without a retry time while retries were off: retry_transcripts plans it
            # at its next round, as below.
            for attempts, last in session.execute(
                select(Video.transcript_attempts, Video.last_attempt_at).where(
                    *waiting, Video.next_retry_at.is_(None)
                )
            ):
                base = _utc(last) if attempts and last is not None else now()
                times.append(next_retry_at(attempts, spec, base) if attempts else now())
        due = min(times, default=None)
        latest_block = session.scalar(select(func.max(Video.last_blocked_at)))
        if due is not None:
            due = _utc(due)
            if latest_block is not None:
                # Nothing is asked during the pause after the latest block.
                due = max(due, _utc(latest_block) + timedelta(hours=spec["cooldown_hours"]))
            due = due.astimezone(ROME).strftime("%d/%m %H:%M") + " (al primo giro di sync)"
        typer.echo(f"prossimo riprovo: {due or 'nessuno'}")
        for state, count in session.execute(
            select(Job.state, func.count()).where(Job.kind == "whisper").group_by(Job.state)
        ):
            typer.echo(f"job Whisper {state}: {count}")


@app.command()
def status():
    with session_factory()() as session:
        for model in (Job, Outbox):
            for item in session.scalars(select(model)):
                typer.echo(
                    f"{model.__tablename__} {item.id} {item.state} attempts={item.attempts} {item.last_error or ''}"
                )


if __name__ == "__main__":
    app()
