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
from knowledge_rag.providers import Providers, month_spend
from knowledge_rag.radar import enrich_pending, import_library, item_counts, radar_rows, reset_items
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


@app.command("worker")
def run_worker(once: bool = False):
    """Run restartable jobs and transactional indexing outbox."""
    cfg, factory, index = services()
    worker(factory, cfg, index, once=once)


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
    result = send_digest(session_factory(), settings(), _week(week), force=force)
    typer.echo(f"Inviati: {result['sent']} · già inviati: {result['skipped']}")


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
