import json
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.orm import aliased

from knowledge_rag.events import ROME
from knowledge_rag.export import export_all
from knowledge_rag.feeds import parse_since
from knowledge_rag.ingestion.manual import read_manual
from knowledge_rag.ingestion.web import extract_urls, read_external
from knowledge_rag.ingestion.youtube import (
    TranscriptUnavailable,
    YouTubeMetadata,
    YouTubeTranscripts,
    parse_video_id,
)
from knowledge_rag.models import (
    Channel,
    Document,
    DocumentLink,
    Job,
    JobStep,
    Manifest,
    Outbox,
    Version,
    Video,
    now,
)
from knowledge_rag.radar import (
    enrich_pending,
    ensure_item,
    import_library,
    process_issue,
    requeue_item,
    sync_feeds,
)
from knowledge_rag.storage import add_link, queue_index, save_document, source_lock

# YouTube may block caption requests from an IP for hours or days. Blocked videos are retried
# a few at a time with growing delays, and a global pause after each new block.
RETRY_DEFAULTS = {
    "enabled": True,
    "batch": 5,  # videos retried per sync round
    "cooldown_hours": 3,  # pause for everyone after the latest block
    "first_delay_hours": 6,  # per-video delay, doubled at every failed attempt...
    "max_delay_hours": 48,  # ...up to this
    "max_attempts": 6,  # caption attempts per video (first one included)
    "spacing_seconds": 90,  # gap between retries of the same round
}
# Local fallback: download the audio and transcribe it with faster-whisper (GPU service).
WHISPER_DEFAULTS = {
    "enabled": False,
    "after_attempts": 2,  # blocked videos go to Whisper after this many caption attempts
    "statuses": ["blocked", "no_transcript", "disabled"],
    "model": "large-v3-turbo",
    "device": "cuda",
    "compute_type": "int8",
    "max_minutes": 120,
    "batch": 30,  # Whisper jobs waiting at most at a time (no burst of audio downloads)
    # Names Whisper should spell right (it hears "Cloud Code" for Claude Code): given to the
    # model as context before the audio. Empty: no hint.
    "vocabulary": (
        "Claude, Claude Code, Anthropic, OpenAI, ChatGPT, Gemini, Obsidian, GitHub, Karpathy, "
        "LangChain, LangGraph, LangSmith, RAG, LLM, MCP, Ollama, Hugging Face."
    ),
}
# Videos waiting for a caption retry: refused by YouTube, an unexpected error, or a first
# request postponed by the circuit breaker (never asked: "postponed", not "blocked").
RETRY_STATUSES = ("blocked", "temporary_error", "postponed")
MANUAL_WHISPER_MINUTES = 600  # length limit of a Whisper job asked by the user
WORKER_SKIPS = ("whisper",)  # handled only by the transcriber service
WHISPER_ROUNDS = 3  # Whisper jobs per video: the first one and two more, a day apart
# In the error of a Whisper job whose audio download YouTube blocked: starts a pause of the
# transcriber (whisper_paused_until). A caption block does not: audio downloads work then.
WHISPER_BLOCKED = "YouTube blocca i download audio"
# Texts a refresh (Ritenta on a ready video) may replace, worst first: a new text replaces
# one of the same or a lower rank. An imported text (no track_type) is never replaced.
REFRESHABLE_TRACKS = ("auto", "whisper", "manual")  # automatic captions, Whisper, human
# In the error of a Whisper job that failed for its own video only (a live stream, no audio
# file): checked again a day later, up to WHISPER_LATER_ROUNDS times, without using one of
# its WHISPER_ROUNDS, and never a sign that Whisper is broken for everyone.
WHISPER_LATER = "Whisper rimandato per questo video"
# A failed audio download: checked again the same way (not one of its rounds), but it
# counts in whisper_failing, since yt-dlp out of date fails for every video.
WHISPER_DOWNLOAD = "Download audio non riuscito"
WHISPER_LATER_ROUNDS = 14
# In the final step of a job that ended without doing its work (the video already had a
# text): says nothing about whether Whisper works.
NOT_RUN = "Non eseguito: il video ha già un testo"
# A job left running past its lease on its last attempt (see claim_job).
INTERRUPTED = "Interrotto senza risultato"
WITHDRAWN_SKIPPED = "Whisper non eseguito: documento ritirato dall'Archivio"
IMPORTED_KEPT = "Ritenta: il testo importato a mano resta, i sottotitoli non lo sostituiscono"


_WARNED = set()


def _warn_once(message):
    """Settings are read in every loop and job: each config.yaml mistake is logged once."""
    if message not in _WARNED:
        _WARNED.add(message)
        print(message, flush=True)


def _section(config, name):
    """A config.yaml section; `name: true/false` is short for `name: {enabled: ...}`."""
    value = (config or {}).get(name)
    if value is None:
        return {}
    if isinstance(value, bool):
        return {"enabled": value}
    if not isinstance(value, dict):
        # Not raised: every caption job, the transcriber and the Elaborazioni page read it.
        _warn_once(f"config.yaml: '{name}' non valido ({value!r}), uso i valori predefiniti")
        return {}
    return value


def _settings(defaults, config, name):
    """Defaults updated with the section; a value of the wrong type keeps its default."""
    merged = dict(defaults)
    for key, value in _section(config, name).items():
        default = defaults.get(key)
        if isinstance(default, list) and isinstance(value, str):
            value = [value]  # e.g. `statuses: blocked`
        if key not in defaults:
            _warn_once(f"config.yaml: {name}.{key} non è un'impostazione nota, ignorata")
            continue
        if isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, int):
            # Hours and seconds may be fractional; counts (batch, attempts) may not.
            kinds = int | float if key.endswith(("_hours", "_minutes", "_seconds")) else int
            ok = isinstance(value, kinds) and not isinstance(value, bool) and value >= 0
        else:
            ok = isinstance(value, type(default))
        if ok:
            merged[key] = value
        else:
            _warn_once(f"config.yaml: {name}.{key} non valido ({value!r}), uso {default!r}")
    return merged


class JobSkipped(RuntimeError):
    """The job cannot do anything now: failed at once, without its retries.

    Not "done", so that a later round can queue the work again (e.g. Whisper for a video
    whose document the user withdrew and then restored).
    """


def retry_settings(config):
    return _settings(RETRY_DEFAULTS, config, "transcript_retry")


def whisper_settings(config):
    return _settings(WHISPER_DEFAULTS, config, "whisper")


def withdrawn_video():
    """SQL condition: the video's document was withdrawn by the user (Archivio)."""
    return (
        select(Document.id)
        .where(Document.video_id == Video.id, Document.enabled.is_(False))
        .exists()
    )


def _is_uuid(value):
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


WHISPER_HEALTH_JOBS = 5  # all of the latest ones failed: Whisper is broken for everyone


def whisper_failing(session, exclude=None):
    """True if the latest finished Whisper jobs all failed (not one video's problem).

    exclude: a job just ended, to judge Whisper as it was when that job ran."""
    final = aliased(JobStep)  # the steps joined below are another use of the table
    latest = session.scalars(
        select(Job.state)
        .join(JobStep, JobStep.job_id == Job.id)
        .where(
            Job.kind == "whisper",
            Job.state.in_(["done", "failed"]),
            Job.id != exclude if exclude is not None else true(),
            # Ended without running Whisper (the video already had a text).
            ~select(final.id).where(final.job_id == Job.id, final.detail == NOT_RUN).exists(),
            # Skipped for a withdrawn document, or a YouTube block (its own pause): says
            # nothing about Whisper itself.
            or_(
                Job.last_error.is_(None),
                ~or_(
                    Job.last_error.contains(WITHDRAWN_SKIPPED),
                    Job.last_error.contains(WHISPER_BLOCKED),
                    Job.last_error.contains(WHISPER_LATER),
                ),
            ),
        )
        .group_by(Job.id, Job.state)
        .order_by(func.max(JobStep.created_at).desc())  # when each one ended
        .limit(WHISPER_HEALTH_JOBS)
    ).all()
    return len(latest) == WHISPER_HEALTH_JOBS and all(state == "failed" for state in latest)


def busy_transcript_videos(session):
    """Ids of the videos with a caption job waiting or running."""
    return [
        uuid.UUID(payload["video_id"])
        for payload in session.scalars(
            select(Job.payload).where(
                Job.kind == "transcript", Job.state.in_(["pending", "retry", "running"])
            )
        )
        if _is_uuid(payload.get("video_id"))
    ]


def _is_withdrawn(session, video_id):
    enabled = session.scalar(select(Document.enabled).where(Document.video_id == video_id))
    return enabled is False


def _aware(value):
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def next_retry_at(attempts, spec, current=None):
    """When to ask YouTube again for captions; None once attempts are exhausted."""
    if attempts >= spec["max_attempts"]:
        return None
    hours = min(spec["max_delay_hours"], spec["first_delay_hours"] * 2 ** max(0, attempts - 1))
    return (current or now()) + timedelta(hours=hours)


def wants_whisper(video, config, spec=None, retries=None):
    """`spec`/`retries`: the settings already read (a round reads them once, not per video)."""
    spec = spec or whisper_settings(config)
    retries = retries or retry_settings(config)
    status = video.acquisition_status
    if not spec["enabled"]:
        return False
    if status in ("blocked", "temporary_error"):
        # Only a video YouTube refused (last_blocked_at): not one postponed by the circuit
        # breaker before its first request, nor one that only hit unexpected errors. A
        # blocked video whose retry then hit such an error (temporary_error) still counts.
        # Without caption retries the attempts of a blocked video never grow: Whisper right
        # away.
        retries_off = not retries["enabled"]
        return (
            "blocked" in spec["statuses"]
            and video.last_blocked_at is not None
            and (
                retries_off
                # Caption attempts stop at max_attempts: never wait for more than that.
                or (video.transcript_attempts or 0)
                >= min(spec["after_attempts"], retries["max_attempts"])
            )
        )
    return status in spec["statuses"]


def enqueue_whisper(session, video, config):
    """Queue Whisper for this video if it needs it; True only when a job was created now.

    At most whisper.batch jobs wait at a time (no burst of audio downloads from one IP, e.g.
    after a large first sync): the others are queued later by retry_transcripts.
    """
    if not wants_whisper(video, config) or _is_withdrawn(session, video.id):
        return False
    if whisper_failing(session):
        return False  # one trial job at a time meanwhile, queued by retry_transcripts
    waiting = session.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.kind == "whisper", Job.state.in_(["pending", "retry"]))
    )
    if waiting >= whisper_settings(config)["batch"]:
        return False
    key = f"whisper:{video.id}"
    return enqueue_new(session, "whisper", {"video_id": str(video.id)}, key)[1]


def retry_transcripts(factory, cfg, config, current=None):
    """Queue caption retries for blocked videos that are due, and Whisper for those that need it."""
    spec, current = retry_settings(config), current or now()
    queued = {"retry": 0, "whisper": 0, "paused_until": None}
    with factory.begin() as session:
        # Global lock before reading any video: acquire_transcript writes attempts and retry
        # times under the same lock, so these reads are never stale (and no deadlock).
        source_lock(session, "transcripts")
        whisper = whisper_settings(config)
        # At most `batch` Whisper jobs wait at a time, new and retry rounds together (no
        # burst of audio downloads from one IP): with the cap full nothing else is read.
        free = whisper["batch"] - session.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.kind == "whisper", Job.state.in_(["pending", "retry"]))
        )
        probe = whisper["enabled"] and whisper_failing(session)
        if probe:
            # Whisper fails for every video (GPU not visible, yt-dlp out of date): one trial
            # job at a time, not counted in its video's rounds, until one works again.
            open_jobs = session.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.kind == "whisper", Job.state.in_(["pending", "retry", "running"]))
            )
            free = min(free, 0 if open_jobs else 1)  # never above whisper.batch
        if whisper["enabled"] and free > 0:
            # Last activity of each failed Whisper job: its latest step (the final failure),
            # not its creation. A new round starts a day after it.
            last_failure = dict(
                session.execute(
                    select(JobStep.job_id, func.max(JobStep.created_at))
                    .join(Job, Job.id == JobStep.job_id)
                    .where(Job.kind == "whisper", Job.state == "failed")
                    .group_by(JobStep.job_id)
                ).all()
            )
            rounds, later, jobs_count, settled = {}, {}, {}, set()
            for job_id, payload, state, created, error in session.execute(
                select(Job.id, Job.payload, Job.state, Job.created_at, Job.last_error).where(
                    Job.kind == "whisper"
                )
            ):
                video_id = payload.get("video_id")
                jobs_count[video_id] = jobs_count.get(video_id, 0) + 1
                if state == "failed" and WHISPER_LATER in (error or ""):
                    later[video_id] = later.get(video_id, 0) + 1  # its own video: not a round
                elif state == "failed" and WITHDRAWN_SKIPPED in (error or ""):
                    pass  # not run at all: uses no round
                elif payload.get("probe") and state == "failed":
                    pass  # a trial failed (Whisper or the download for everyone): nothing used
                elif state == "failed" and WHISPER_DOWNLOAD in (error or ""):
                    later[video_id] = later.get(video_id, 0) + 1  # not one of its rounds
                else:
                    rounds[video_id] = rounds.get(video_id, 0) + 1
                if state != "failed" or _aware(
                    last_failure.get(job_id) or created
                ) > current - timedelta(hours=24):
                    settled.add(video_id)  # a job open or done, or a failure too recent
            # Small columns only (wants_whisper needs no more): no full rows every round.
            candidates = session.execute(
                select(
                    Video.id,
                    Video.acquisition_status,
                    Video.transcript_attempts,
                    Video.last_blocked_at,
                )
                .where(
                    Video.acquisition_status.in_([*whisper["statuses"], "temporary_error"]),
                    ~withdrawn_video(),  # the user removed it: no text to fetch any more
                )
                .order_by(Video.published_at.desc())
            )
            for video in candidates:
                if queued["whisper"] >= free:
                    break  # the rest in the next rounds
                past = rounds.get(str(video.id), 0)
                checks = later.get(str(video.id), 0)
                if (
                    str(video.id) in settled
                    or past >= WHISPER_ROUNDS
                    or checks >= WHISPER_LATER_ROUNDS
                ):
                    continue
                if not wants_whisper(video, config, whisper, spec):
                    continue
                # The first job, or (every job failed, e.g. yt-dlp blocked during the same
                # IP block) a new round a day later, a limited number of times.
                # Numbered by all its jobs (rounds, later checks, trials): a new key each time.
                total = jobs_count.get(str(video.id), 0)
                key = f"whisper:{video.id}:{total}" if total else f"whisper:{video.id}"
                payload = {"video_id": str(video.id)}
                if probe:
                    payload["probe"] = True
                queued["whisper"] += enqueue_new(session, "whisper", payload, key)[1]
        # A video whose caption job is still waiting or running (e.g. reset with Ritenta)
        # gets no second request at the same time.
        busy = busy_transcript_videos(session)
        never_asked = Video.transcript_attempts == 0  # postponed by the circuit breaker
        # Even without retries, nothing is asked during the pause after the latest block.
        latest_block = session.scalar(select(func.max(Video.last_blocked_at)))
        pause = timedelta(hours=spec["cooldown_hours"])
        if latest_block and _aware(latest_block) > current - pause:
            queued["paused_until"] = _aware(latest_block) + pause
            return queued  # still inside the pause after the latest block
        if not spec["enabled"]:
            # No caption retries, but a video never asked (postponed before they were turned
            # off, or whose first job was abandoned) still gets its first request: a batch
            # per round, spaced, as the retries.
            position = 0
            for video in session.scalars(
                select(Video)
                .where(
                    Video.acquisition_status.in_(RETRY_STATUSES),
                    never_asked,
                    Video.next_retry_at.is_not(None),
                    Video.next_retry_at <= current,
                    Video.id.not_in(busy),
                    ~withdrawn_video(),
                )
                .order_by(Video.next_retry_at)
            ):
                due_at = int(_aware(video.next_retry_at).timestamp())
                key = f"transcript:{video.id}:0:{due_at}"
                if queued["retry"] >= spec["batch"] and not session.scalar(
                    select(Job.id).where(Job.dedupe_key == key)
                ):
                    continue  # this round's batch is full: asked in a later round
                job, created = enqueue_new(session, "transcript", {"video_id": str(video.id)}, key)
                if created:
                    job.next_attempt_at = current + timedelta(
                        seconds=position * spec["spacing_seconds"]
                    )
                    position += 1
                    queued["retry"] += 1
                elif job.state in ("done", "failed"):
                    video.next_retry_at = None  # its one request ended: nothing more is asked
            return queued
        # Left without a retry time while retries were off (blocked then, or its one request
        # ended): now that they are on, it gets one, from its latest attempt.
        for video in session.scalars(
            select(Video).where(
                Video.acquisition_status.in_(RETRY_STATUSES),
                Video.next_retry_at.is_(None),
                Video.transcript_attempts < spec["max_attempts"],
                Video.id.not_in(busy),
                ~withdrawn_video(),
            )
        ):
            attempts = video.transcript_attempts or 0
            video.next_retry_at = (
                next_retry_at(attempts, spec, _aware(video.last_attempt_at) or current)
                if attempts
                else current  # never asked: its first request now
            )
        session.flush()
        due = session.scalars(
            select(Video)
            .where(
                Video.acquisition_status.in_(RETRY_STATUSES),
                Video.next_retry_at.is_not(None),
                Video.next_retry_at <= current,
                # Never past the limit, even one lowered after the retry time was set.
                Video.transcript_attempts < spec["max_attempts"],
                Video.id.not_in(busy),
                ~withdrawn_video(),  # the user removed it from the archive: do not bring it back
            )
            .order_by(Video.next_retry_at)  # the longest waiting first
        ).all()
        position = 0  # only created jobs are spaced: the first one starts right away
        for video in due:
            # One job per (attempt count, due time). Attempts are counted only by an answer
            # from YouTube (acquire_transcript) or below, by a retry that ended without one;
            # a retry postponed by the circuit breaker gets a new due time, hence a new job.
            due_at = int(_aware(video.next_retry_at).timestamp())
            key = f"transcript:{video.id}:{video.transcript_attempts}:{due_at}"
            if queued["retry"] >= spec["batch"] and not session.scalar(
                select(Job.id).where(Job.dedupe_key == key)
            ):
                continue  # `batch` new requests per round: the others in a later round
            job, created = enqueue_new(session, "transcript", {"video_id": str(video.id)}, key)
            # next_retry_at stays until the job has a result (acquire_transcript sets it
            # again): while the job waits, the same key finds it and nothing is duplicated.
            if created:
                job.next_attempt_at = current + timedelta(
                    seconds=position * spec["spacing_seconds"]
                )
                position += 1
                queued["retry"] += 1
            elif job.state in ("done", "failed"):
                # The retry ended without a result (e.g. it kept crashing): count it and
                # move on with the usual delay, so the video is neither stuck nor retried
                # forever.
                video.transcript_attempts = (video.transcript_attempts or 0) + 1
                video.next_retry_at = next_retry_at(video.transcript_attempts, spec, current)
    return queued


def video_item(session, document, video, channel_name, text=None):
    """One radar item per video; the transcript (active version) is used when available."""
    item = ensure_item(
        session,
        document,
        "video",
        f"doc:{document.id}",
        title=video.title,
        url=video.url,
        text=text,
        source_name=channel_name,
        published_at=video.published_at,
    )
    if text is None and item.text is not None:
        # A transcript arrived after a description-only item (e.g. after a YouTube block):
        # analyse it again on the full text, even if the description was already analysed.
        item.text = None
        requeue_item(item)
    return item


def load_config(cfg):
    if not cfg.config_file.exists():
        return {"channels": [], "languages": ["it", "en"], "glossary": {}}
    value = yaml.safe_load(cfg.config_file.read_text(encoding="utf-8")) or {}
    if not isinstance(value, dict):
        raise ValueError("config.yaml must be a mapping")
    return value


def enqueue(session, kind, payload, key):
    return enqueue_new(session, kind, payload, key)[0]


def enqueue_new(session, kind, payload, key):
    """The job with this dedupe key, and whether it was created now."""
    source_lock(session, key)
    existing = session.scalar(select(Job).where(Job.dedupe_key == key))
    if existing:
        return existing, False
    job = Job(kind=kind, payload=payload, dedupe_key=key)
    session.add(job)
    session.flush()
    return job, True


def enqueue_sync(session, cfg):
    # One durable job per interval, shared by CLI, worker startup and UI.
    bucket = int(datetime.now(UTC).timestamp() // (cfg.sync_interval_minutes * 60))
    return enqueue(session, "sync", {}, f"sync:{bucket}")


def claim_job(factory, cfg, only=None, skip=WORKER_SKIPS):
    """Next runnable job; `only` restricts to some kinds, `skip` leaves kinds to another service."""
    with factory.begin() as session:
        current = now()
        # A job whose last allowed attempt was interrupted (container restarted, out of
        # memory) would otherwise stay "running" forever: mark it failed.
        for abandoned in session.scalars(
            select(Job)
            .where(
                Job.state == "running",
                Job.lease_until < current,
                Job.attempts >= cfg.max_job_attempts,
            )
            .with_for_update(skip_locked=True)
        ):
            # The interruption, not the error of an earlier attempt (already in its step).
            abandoned.state, abandoned.last_error = "failed", INTERRUPTED
            # The token stays: a runner still alive (its heartbeat only lost for a while,
            # e.g. a database restart) may still record a success (see finish_job).
            abandoned.lease_until = None
            if abandoned.kind == "whisper":
                _trial_if_broken(session, abandoned)
            _drop_manual(abandoned)
            if abandoned.kind == "transcript":
                _back_to_retries(session, cfg, abandoned, current)
            session.add(
                JobStep(
                    job_id=abandoned.id,
                    attempt=abandoned.attempts,
                    state="failed",
                    detail=abandoned.last_error,
                )
            )
        query = select(Job).where(
            Job.attempts < cfg.max_job_attempts,
            or_(
                and_(Job.state.in_(["pending", "retry"]), Job.next_attempt_at <= current),
                and_(Job.state == "running", Job.lease_until < current),
            ),
        )
        if only:
            query = query.where(Job.kind.in_(only))
        elif skip:
            query = query.where(Job.kind.not_in(skip))
        job = session.scalar(
            query.order_by(Job.created_at).with_for_update(skip_locked=True).limit(1)
        )
        if job is None:
            return None
        job.state, job.attempts = "running", job.attempts + 1
        job.lease_until = current + timedelta(seconds=cfg.job_lease_seconds)
        job.lease_token = str(uuid.uuid4())
        session.add(JobStep(job_id=job.id, attempt=job.attempts, state="started"))
        return {"id": job.id, "token": job.lease_token, "kind": job.kind, "payload": job.payload}


# Failures that belong to one video, never to Whisper broken for everyone (a download
# error may be either: an outdated yt-dlp fails them all).
PER_VIDEO_MARKERS = (WHISPER_LATER, WHISPER_BLOCKED, WITHDRAWN_SKIPPED)


def _trial_if_broken(session, job):
    """A Whisper job already queued when Whisper broke for everyone, failed for that reason:
    a trial, not one of its video's rounds (as the jobs queued meanwhile, one at a time).
    A failure of its own video (live, unavailable, withdrawn) still counts as usual."""
    if not any(marker in (job.last_error or "") for marker in PER_VIDEO_MARKERS):
        if whisper_failing(session, exclude=job.id):  # broken before this one ran
            job.payload = {**job.payload, "probe": True}


def _drop_manual(job):
    """Ritenta lasts until the job ends (its quick retries included), not beyond."""
    if job.payload.get("manual"):
        job.payload = {k: v for k, v in job.payload.items() if k != "manual"}


def _back_to_retries(session, cfg, job, current):
    """A caption job ended without a result: its video must not stay "pending" with no job.

    E.g. interrupted at its last attempt, or failing before acquire_transcript could write
    a status (unreadable config.yaml). The video goes back to the retries.
    """
    if not _is_uuid(job.payload.get("video_id")):
        return  # malformed payload: nothing to put back (and never a crash of the loops)
    # Row lock and fresh read: a fetch or an import may be committing "ready".
    video = session.scalar(
        select(Video)
        .where(Video.id == uuid.UUID(job.payload["video_id"]))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if video is None or video.acquisition_status not in ("pending", "temporary_error"):
        return
    try:
        spec = retry_settings(load_config(cfg))
    except Exception:
        spec = RETRY_DEFAULTS  # a broken config.yaml must not stop every worker
    video.acquisition_status = "temporary_error"
    video.last_error = job.last_error
    if video.next_retry_at is None:
        if spec["enabled"]:
            attempts = max(1, video.transcript_attempts or 0)
            video.next_retry_at = next_retry_at(attempts, spec, current)
        elif not video.transcript_attempts:
            # Without retries a never-asked video is still requested once.
            video.next_retry_at = current


def safe_error(exc, cfg):
    message = f"{type(exc).__name__}: {str(exc)[:1500]}"
    for secret in (cfg.youtube_api_key, cfg.provider_api_key, cfg.qdrant_api_key):
        if secret.get_secret_value():
            message = message.replace(secret.get_secret_value(), "[redacted]")
    # Database/connection exceptions may include credentials in URL form.
    import re

    return re.sub(r"(\w+://)[^/@\s]+:[^/@\s]+@", r"\1[redacted]@", message)


def finish_job(factory, cfg, claimed, error=None, note=None):
    """`note`: detail of the final step of a job done (e.g. NOT_RUN)."""
    with factory.begin() as session:
        job = session.get(Job, claimed["id"], with_for_update=True)
        if job.lease_token != claimed["token"]:
            return
        if job.state != "running":
            # Failed by the sweep while its runner was still alive: only a success is
            # recorded now (the work is done); a failure changes nothing.
            if error and WHISPER_BLOCKED in safe_error(error, cfg):
                # The state stays, but the block is recorded: the transcriber pauses on it.
                session.add(
                    JobStep(
                        job_id=job.id,
                        attempt=job.attempts,
                        state=job.state,
                        detail=safe_error(error, cfg),
                    )
                )
            if error or not (job.state == "failed" and job.last_error == INTERRUPTED):
                return
        job.lease_until = None
        if error:
            job.last_error = safe_error(error, cfg)
            ended = job.attempts >= cfg.max_job_attempts or isinstance(error, JobSkipped)
            job.state = "failed" if ended else "retry"
            job.next_attempt_at = now() + timedelta(seconds=min(3600, 15 * 2**job.attempts))
        else:
            job.state, job.last_error = "done", None
        if job.kind == "transcript" and job.state == "failed":
            _back_to_retries(session, cfg, job, now())
        if job.kind == "whisper" and job.state == "failed":
            _trial_if_broken(session, job)
        if job.state in ("done", "failed"):
            _drop_manual(job)
        session.add(
            JobStep(
                job_id=job.id,
                attempt=job.attempts,
                state=job.state,
                detail=job.last_error or (note if job.state == "done" else None),
            )
        )


def store_video(session, config, channel_id, video_data):
    """Save one video (new or known), queue its captions and keep its document and links."""
    source_lock(session, video_data["youtube_video_id"])
    video = session.scalar(
        select(Video).where(Video.youtube_video_id == video_data["youtube_video_id"])
    )
    if video is None:
        video = Video(channel_id=channel_id, **video_data)
        session.add(video)
        session.flush()
    if video.acquisition_status == "pending":
        enqueue(
            session,
            "transcript",
            {"video_id": str(video.id)},
            f"transcript:{video.id}",
        )
    # Capture descriptions/references even if captions are unavailable.
    document = session.scalar(
        select(Document).where(Document.source_key == f"youtube:{video.youtube_video_id}")
    )
    if document is None:
        document = Document(
            source_key=f"youtube:{video.youtube_video_id}",
            source_type="youtube_transcript",
            title=video.title,
            url=video.url,
            video_id=video.id,
        )
        session.add(document)
        session.flush()
    for encountered, canonical in extract_urls(video.description)[
        : config.get("max_external_links", 5)
    ]:
        link = add_link(session, document, encountered, canonical)
        if config.get("fetch_external", False) and link.status == "pending":
            enqueue(
                session,
                "external",
                {"link_id": str(link.id)},
                f"external:{link.id}",
            )
    return video


def add_videos(factory, cfg, references, metadata=None, whisper=False):
    """Add single videos by URL or id, outside the configured channels.

    Their channel is recorded (not added to config.yaml, so it is not followed); each new
    video gets its caption job, then the usual path: retries, Whisper, analysis.
    `whisper`: also queue a local Whisper transcription (better punctuation and names than
    automatic captions); it replaces automatic captions, never the author's or an import.
    Returns one dict per reference: id, title, outcome, document_id (None if not added).
    """
    config = load_config(cfg)
    results, ids = [], []
    for reference in references:
        try:
            video_id = parse_video_id(reference)
        except ValueError as exc:
            results.append({"id": reference, "title": None, "outcome": str(exc)})
            continue
        if video_id not in ids:
            ids.append(video_id)
    if not ids:
        return results
    own = metadata is None
    metadata = metadata or YouTubeMetadata(cfg.youtube_api_key.get_secret_value())
    try:
        found = {v["youtube_video_id"]: v for v in metadata.videos_by_id(ids)}
    finally:
        if own:
            metadata.close()
    whisper_on = whisper_settings(config)["enabled"]
    for video_id in ids:
        result = {"id": video_id, "title": None, "outcome": "", "document_id": None}
        results.append(result)
        data = found.get(video_id)
        if data is None:
            result["outcome"] = "non trovato su YouTube (privato, rimosso o ID errato)"
            continue
        result["title"] = data["title"]
        channel_data = data.pop("channel")
        data.pop("duration", None)
        if data.pop("is_live", False):
            result["outcome"] = "diretta in corso o programmata: riprovare quando è finita"
            continue
        with factory.begin() as session:
            source_lock(session, channel_data["id"])
            channel = session.scalar(
                select(Channel).where(Channel.youtube_channel_id == channel_data["id"])
            )
            if channel is None:
                channel = Channel(
                    youtube_channel_id=channel_data["id"],
                    name=channel_data["name"],
                    uploads_playlist_id=channel_data["playlist"],
                )
                session.add(channel)
                session.flush()
            known = session.scalar(select(Video.id).where(Video.youtube_video_id == video_id))
            video = store_video(session, config, channel.id, data)
            document = session.scalar(
                select(Document).where(Document.source_key == f"youtube:{video_id}")
            )
            result["document_id"] = str(document.id)
            outcome = ["già presente" if known else "aggiunto"]
            if not document.enabled:
                outcome.append("ritirato dall'Archivio: ripristinarlo da lì per usarlo")
            if whisper:
                if not whisper_on:
                    outcome.append("Whisper non attivo (whisper.enabled in config.yaml)")
                elif (track := _active_track(session, video.id)) in ("whisper", "manual") or (
                    track is None and video.acquisition_status == "ready"  # imported text
                ):
                    outcome.append("testo già migliore dei sottotitoli automatici")
                else:
                    # Asked by the user: as Ritenta (no length limit, replaces automatic captions).
                    job, created = enqueue_new(
                        session,
                        "whisper",
                        {"video_id": str(video.id), "manual": True},
                        f"whisper:{video.id}",
                    )
                    outcome.append(
                        "Whisper in coda"
                        if created or job.state in ("pending", "retry", "running")
                        else f"Whisper già eseguito ({job.state}): Elaborazioni → Ritenta"
                    )
            result["outcome"] = ", ".join(outcome)
    return results


def sync_channels(factory, cfg, metadata=None, channels=None):
    config = load_config(cfg)
    own = metadata is None
    metadata = metadata or YouTubeMetadata(cfg.youtube_api_key.get_secret_value())
    try:
        for item in config.get("channels", []) if channels is None else channels:
            if not item.get("enabled", True):
                continue
            resolved = metadata.resolve_channel(item["reference"])
            with factory.begin() as session:
                source_lock(session, resolved["id"])
                channel = session.scalar(
                    select(Channel).where(Channel.youtube_channel_id == resolved["id"])
                )
                if channel is None:
                    channel = Channel(
                        youtube_channel_id=resolved["id"],
                        name=resolved["name"],
                        uploads_playlist_id=resolved["playlist"],
                    )
                    session.add(channel)
                    session.flush()
                channel_id, checked = channel.id, channel.last_checked_at
            # Cover a long offline interval as well as the configured lookback window.
            days = config.get("initial_days", 30)
            max_initial = config.get("initial_max_videos", 10)
            since = parse_since(item.get("since"))
            if since:
                # A per-channel start date replaces the global window and count limit.
                days, max_initial = max(1, (now() - since).days + 1), 0
            if checked:
                checked = checked.replace(tzinfo=UTC) if checked.tzinfo is None else checked
                recent = (now() - checked).days + 2
                # With a start date, later runs only need the period since the last check.
                days = min(days, recent) if since else max(days, recent)
            for video_data in metadata.videos(
                resolved["playlist"],
                days=days,
                max_initial=max_initial,
                initial=checked is None,
            ):
                if since and video_data["published_at"] < since:
                    continue
                if video_data.pop("is_live", False) and not config.get("include_live", False):
                    continue
                video_data.pop(
                    "duration", None
                )  # Shorts are included; duration alone cannot identify them.
                with factory.begin() as session:
                    store_video(session, config, channel_id, video_data)
            with factory.begin() as session:
                session.get(Channel, channel_id).last_checked_at = now()
    finally:
        if own:
            metadata.close()


def run_sync(factory, cfg, metadata=None, fetch=None):
    """Channels, feeds and library are independent: one failing source does not block others."""
    config = load_config(cfg)
    errors = []
    for channel in config.get("channels", []) or []:
        if not channel.get("enabled", True):
            continue
        # Each channel is isolated: a wrong handle must not block the other channels.
        try:
            sync_channels(factory, cfg, metadata, channels=[channel])
        except Exception as exc:
            errors.append(f"YouTube {channel.get('reference')}: {safe_error(exc, cfg)}")
    try:
        retry_transcripts(factory, cfg, config)
    except Exception as exc:
        # Logged, not a failure of the sync: retrying it would fetch every channel again
        # (YouTube Data API quota) for a step that runs again at the next sync anyway.
        print("Ripresa trascrizioni non riuscita:", safe_error(exc, cfg), flush=True)
    feed_args = {"fetch": fetch} if fetch else {}
    errors += sync_feeds(factory, cfg, config, enqueue=enqueue, **feed_args)
    if (config.get("library") or {}).get("enabled"):
        with factory.begin() as session:
            # The library is re-scanned at most once a day; unchanged files are no-ops.
            day = datetime.now(UTC).date().isoformat()
            enqueue(session, "library", {}, f"library:{day}")
    if errors:
        raise RuntimeError("Some sources failed: " + " | ".join(errors))


def _description_item(session, data, video):
    """Without a transcript the radar still sees the video through title and description."""
    document = session.scalar(select(Document).where(Document.source_key == data["source_key"]))
    if document is not None:
        video_item(
            session,
            document,
            video,
            data["metadata"]["channel"],
            text=f"{video.title}\n\n{video.description}",
        )


def acquire_transcript(factory, cfg, video_id, provider=None, source="captions", manual=False):
    """Captions from YouTube (source="captions") or local Whisper transcription ("whisper").

    `manual` (Elaborazioni → Ritenta) asks YouTube even during the pause after a block, and
    fetches the captions again even if the video already has a text.
    Every write takes the global lock and re-reads the video first: a fetch takes seconds
    (captions) or minutes (Whisper), and another job or an import may finish meanwhile.
    """
    with factory() as session:
        video = session.get(Video, uuid.UUID(video_id))
        refresh = video.acquisition_status == "ready"  # manual, or Whisper over auto captions
        if refresh and not manual and not _whisper_upgrade(session, video.id, source):
            # Already transcribed (captions arrived while Whisper was queued, or Whisper
            # finished while a caption retry was queued): nothing left to ask.
            return NOT_RUN
        # Removed by the user from the archive: only Ritenta brings it back.
        withdrawn = not manual and _is_withdrawn(session, video.id)
        if withdrawn and source == "whisper":
            raise JobSkipped(WITHDRAWN_SKIPPED)  # failed, not done: Whisper can come back
        imported = refresh and _active_track(session, video.id) not in REFRESHABLE_TRACKS
        channel = session.get(Channel, video.channel_id)
        data = {
            "source_key": f"youtube:{video.youtube_video_id}",
            "source_type": "youtube_transcript",
            "title": video.title,
            "url": video.url,
            "video_id": video.id,
            "metadata": {
                "channel_id": str(channel.id),
                "channel": channel.name,
                "published_at": video.published_at.isoformat(),
            },
        }
        external_id, video_url = video.youtube_video_id, video.url
    if withdrawn:
        _withdrawn_retry_kept(factory, data["source_key"], video_id)
        return
    if imported:
        # An imported text: better than captions, never replaced. Said, not done silently.
        with factory.begin() as session:
            source_lock(session, data["source_key"])
            session.get(Video, uuid.UUID(video_id)).last_error = IMPORTED_KEPT
        return
    config = load_config(cfg)
    if source == "captions" and not manual:
        # Circuit breaker (with or without retries): another video was just blocked. Do not
        # ask YouTube again now, not even for a new video (that would extend the block): the
        # request moves after the pause, without counting an attempt, and is then made by
        # retry_transcripts (its first request is made even with retries off).
        with factory.begin() as session:
            source_lock(session, data["source_key"])  # global lock before any row update
            latest_block = session.scalar(
                select(func.max(Video.last_blocked_at)).where(Video.id != uuid.UUID(video_id))
            )
            pause = timedelta(hours=retry_settings(config)["cooldown_hours"])
            if latest_block and _aware(latest_block) > now() - pause:
                postponed = session.get(Video, uuid.UUID(video_id))
                if postponed.acquisition_status == "ready":
                    return  # a text arrived meanwhile: nothing to postpone
                # Never earlier than a retry already planned (e.g. after an unexpected error).
                postponed.next_retry_at = max(
                    _aware(latest_block) + pause, _aware(postponed.next_retry_at) or now()
                )
                if postponed.acquisition_status == "temporary_error":
                    return  # its own error stays visible: this video was not blocked
                postponed.last_error = (
                    "Rimandato al "
                    + postponed.next_retry_at.astimezone(ROME).strftime("%d/%m %H:%M")
                    + ": pausa dopo un blocco di YouTube"
                )
                if postponed.acquisition_status == "pending":
                    # Never asked: not "blocked" (YouTube never refused it), in the radar by
                    # its description meanwhile.
                    postponed.acquisition_status = "postponed"
                    _description_item(session, data, postponed)
                return
    try:
        if source == "whisper":
            from knowledge_rag.ingestion.whisper import WhisperTranscripts

            spec = whisper_settings(config)
            if manual:
                # Asked by the user for this video (add-video --whisper, Ritenta): the length
                # limit, meant for live replays found by the channel sync, does not apply.
                spec = {**spec, "max_minutes": max(spec["max_minutes"], MANUAL_WHISPER_MINUTES)}
            result = (provider or WhisperTranscripts(spec)).fetch(video_url)
        else:
            result = (provider or YouTubeTranscripts()).fetch(
                external_id, config.get("languages", ["it", "en"])
            )
    except TranscriptUnavailable as exc:
        if source == "whisper":
            # The caption status (blocked, no_transcript) stays: caption retries continue.
            with factory.begin() as session:
                source_lock(session, data["source_key"])
                video = session.get(Video, uuid.UUID(video_id))
                ready = video.acquisition_status == "ready"
                if not ready:
                    video.last_error = f"Whisper: {exc}"
            if exc.status == "whisper_blocked":
                # Raised even if a text arrived meanwhile: the block pauses the transcriber
                # for every video (the next downloads would only extend it).
                raise RuntimeError(f"Whisper: {WHISPER_BLOCKED}: {exc}") from exc
            if ready and not refresh:
                return NOT_RUN  # a text arrived meanwhile: no verdict on Whisper itself
            if exc.status == "whisper_skipped":
                # E.g. longer than whisper.max_minutes: retrying would not help. Said in the
                # job's last step (a ready video shows no last_error).
                return f"Whisper non eseguito: {exc}"
            if exc.status == "whisper_later":
                # Its quick retries would not help (a live stream lasts hours): failed at
                # once, a new round a day later.
                raise JobSkipped(f"Whisper: {WHISPER_LATER}: {exc}") from exc
            # A download error (e.g. a 403 on one format, or yt-dlp out of date): quick
            # retries by the job's backoff, then checked again a day later without using
            # one of its rounds. Several in a row still mean that Whisper is broken.
            raise RuntimeError(f"Whisper: {WHISPER_DOWNLOAD}: {exc}") from exc
        with factory.begin() as session:
            # Global lock first, then the video row, as in retry_transcripts: taking it later
            # (in enqueue_whisper) could deadlock with a concurrent retry round.
            source_lock(session, data["source_key"])
            video = session.get(Video, uuid.UUID(video_id))
            if exc.status == "blocked":
                video.last_blocked_at = now()  # starts the pause for everyone
            if video.acquisition_status == "ready":
                if refresh:
                    # Refresh asked by the user: the text stays. Not raised: retrying at once
                    # would only ask YouTube again during the block.
                    video.last_error = f"Sottotitoli non aggiornati: {exc}"
                return  # otherwise a text arrived meanwhile: keep it
            video.acquisition_status, video.last_error = exc.status, str(exc)
            video.transcript_attempts = (video.transcript_attempts or 0) + 1
            video.last_attempt_at = now()
            retries = retry_settings(config)
            video.next_retry_at = (
                next_retry_at(video.transcript_attempts, retries)
                if exc.status == "blocked" and retries["enabled"]
                else None
            )
            enqueue_whisper(session, video, config)
            _description_item(session, data, video)
        return
    except Exception as exc:
        spec = retry_settings(config)
        with factory.begin() as session:
            source_lock(session, data["source_key"])
            video = session.get(Video, uuid.UUID(video_id))
            if video.acquisition_status == "ready":
                if refresh:
                    raise  # refresh asked by the user: keep the text, show the failure
                # A text arrived meanwhile: this failure no longer matters (and says
                # nothing about Whisper working).
                return NOT_RUN if source == "whisper" else None
            if source == "whisper":
                video.last_error = f"Whisper: {safe_error(exc, cfg)}"
            else:
                video.acquisition_status = "temporary_error"
                video.last_error = safe_error(exc, cfg)
                if spec["enabled"] and video.next_retry_at is None:
                    # Unexpected error (network, library): the job retries soon with its own
                    # backoff (raise below, visible in Elaborazioni). If it keeps failing,
                    # retry_transcripts takes the video again at this time and counts the
                    # attempt then. A retry already scheduled keeps its time, so that
                    # retry_transcripts sees its job ended without a result. Not a block:
                    # last_blocked_at (the pause) is untouched.
                    video.next_retry_at = next_retry_at(
                        max(1, video.transcript_attempts or 0), spec
                    )
        raise
    data["segments"] = result["segments"]
    data["metadata"].update(result["metadata"])
    with factory.begin() as session:
        source_lock(session, data["source_key"])
        video = session.get(Video, uuid.UUID(video_id))
        if video.acquisition_status == "ready" and not refresh:
            if not manual and not _whisper_upgrade(session, video.id, source):
                # A text arrived while this one was being fetched (captions, Whisper or an
                # import by the user, which takes minutes to transcribe): keep the first one.
                return
            refresh = True  # compared below with the text that arrived meanwhile
        if not manual and _is_withdrawn(session, video.id):
            # Withdrawn while the text was being fetched: not brought back, nothing more
            # to ask for it.
            if source == "whisper":
                raise JobSkipped(WITHDRAWN_SKIPPED)
            _keep_for_restore(video)
            return
        if refresh:
            track = _active_track(session, video.id)
            # Never a worse text: automatic captions do not replace Whisper or human captions,
            # and an imported text (the user's own, usually the best) is never replaced.
            new = data["metadata"].get("track_type")
            if (
                track not in REFRESHABLE_TRACKS
                or new not in REFRESHABLE_TRACKS
                or REFRESHABLE_TRACKS.index(new) < REFRESHABLE_TRACKS.index(track)
            ):
                video.last_error = (
                    "Trascrizione Whisper non usata"
                    if source == "whisper"
                    else "Sottotitoli non usati"
                ) + ": il testo attuale è migliore"
                return
        previous = session.scalar(
            select(Document.active_version_id).where(Document.source_key == data["source_key"])
        )
        document, version = save_document(session, cfg, data, config.get("glossary", {}))
        video.acquisition_status, video.last_error = "ready", None
        video.next_retry_at = None
        item = video_item(session, document, video, data["metadata"]["channel"])
        if refresh and version.id != previous:
            # A refresh replaced the text: the radar analyses the new one.
            requeue_item(item)


def _withdrawn_retry_kept(factory, source_key, video_id):
    with factory.begin() as session:
        source_lock(session, source_key)
        _keep_for_restore(session.get(Video, uuid.UUID(video_id)))


def _keep_for_restore(video):
    """Captions not asked because the document is withdrawn: no attempt counted.

    A new due time (hence a new job key) for when the document is restored: the retry round
    skips withdrawn videos, and would otherwise count this job, ended without asking
    YouTube, as an attempt. A never-asked video joins the retries for the same reason.
    """
    if video.acquisition_status == "pending":
        video.acquisition_status = "temporary_error"
        video.last_error = "Documento ritirato: sottotitoli non ancora chiesti"
        video.next_retry_at = now()
    elif video.acquisition_status != "ready" and video.next_retry_at is not None:
        video.next_retry_at = now()


def _whisper_upgrade(session, video_id, source):
    """A queued Whisper job still runs on a video with only automatic captions: better text."""
    return source == "whisper" and _active_track(session, video_id) == "auto"


def _active_track(session, video_id):
    """track_type of the video's active text: auto/manual (captions), whisper, None (import)."""
    metadata = session.scalar(
        select(Version.metadata_json)
        .join(Document, Document.active_version_id == Version.id)
        .where(Document.video_id == video_id)
    )
    return (metadata or {}).get("track_type")


def import_data(factory, cfg, data):
    with factory.begin() as session:
        # Global lock before touching the video row, as in acquire_transcript (no deadlock
        # with a caption or Whisper job finishing for the same video).
        source_lock(session, data["source_key"])
        video = None
        # Manual subtitles can repair a known video's missing/blocked transcript.
        if data["source_key"].startswith("youtube:"):
            video = session.scalar(
                select(Video).where(Video.youtube_video_id == data["source_key"].split(":", 1)[1])
            )
            if video:
                data["video_id"], data["title"] = video.id, video.title
                channel = session.get(Channel, video.channel_id)
                data.setdefault("metadata", {}).update(
                    {
                        "channel_id": str(channel.id),
                        "channel": channel.name,
                        "published_at": video.published_at.isoformat(),
                    }
                )
                video.acquisition_status, video.last_error = "ready", None
        previous = session.scalar(
            select(Document.active_version_id).where(Document.source_key == data["source_key"])
        )
        document, version = save_document(session, cfg, data, load_config(cfg).get("glossary", {}))
        if video is not None:
            item = video_item(session, document, video, data["metadata"]["channel"])
            if previous is not None and version.id != previous:
                # The imported text replaced another one: the radar analyses the new one.
                requeue_item(item)
        return document.id, version.id


def load_demo(factory, cfg, fixture=Path("tests/fixtures/demo.json")):
    content = json.loads(Path(fixture).read_text(encoding="utf-8"))
    for data in content:
        import_data(factory, cfg, data)


def execute_job(factory, cfg, claimed):
    kind, payload = claimed["kind"], claimed["payload"]
    if kind == "sync":
        run_sync(factory, cfg)
    elif kind == "newsletter_issue":
        process_issue(factory, cfg, payload)
    elif kind == "library":
        import_library(factory, cfg, load_config(cfg))
    elif kind == "transcript":
        return acquire_transcript(
            factory, cfg, payload["video_id"], manual=payload.get("manual", False)
        )
    elif kind == "whisper":
        return acquire_transcript(
            factory, cfg, payload["video_id"], source="whisper", manual=payload.get("manual", False)
        )
    elif kind == "import":
        root = cfg.import_dir.resolve()
        path = (root / payload["filename"]).resolve()
        if path.parent != root:
            raise ValueError("Import path must be inside the configured import directory")
        data = read_manual(
            path,
            source_key=payload.get("source_key"),
            title=payload.get("title"),
            video_id=payload.get("youtube_video_id"),
        )
        import_data(factory, cfg, data)
    elif kind == "external":
        with factory() as session:
            link = session.get(DocumentLink, uuid.UUID(payload["link_id"]))
            url = link.canonical_url
        try:
            data = read_external(url)
            with factory.begin() as session:
                document, _ = save_document(session, cfg, data)
                link = session.get(DocumentLink, uuid.UUID(payload["link_id"]))
                link.target_document_id, link.status, link.last_error = document.id, "ready", None
        except Exception as exc:
            with factory.begin() as session:
                link = session.get(DocumentLink, uuid.UUID(payload["link_id"]))
                link.status, link.last_error = "error", safe_error(exc, cfg)
            raise
    else:
        raise ValueError(f"Unknown job kind: {kind}")


def pump_outbox(factory, cfg, index):
    with factory.begin() as session:
        event = session.scalar(
            select(Outbox)
            .where(
                Outbox.state.in_(["pending", "retry"]),
                Outbox.next_attempt_at <= now(),
                Outbox.attempts < cfg.max_job_attempts,
            )
            .order_by(Outbox.generation, Outbox.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if event is None:
            return False
        event.attempts += 1
        try:
            with session.begin_nested():
                index.apply(session, event)
            event.state, event.last_error = "done", None
        except Exception as exc:
            event.state = "failed" if event.attempts >= cfg.max_job_attempts else "retry"
            event.last_error = safe_error(exc, cfg)
            event.next_attempt_at = now() + timedelta(seconds=min(3600, 15 * 2**event.attempts))
        return True


def retry_job(session, job_id):
    # Global lock first, as in retry_transcripts: each sees the other's new caption job.
    source_lock(session, "transcripts")
    job = session.get(Job, job_id, with_for_update=True)
    if job is None:
        raise ValueError("Unknown job")
    if job.lease_until and job.lease_until.tzinfo is None:
        job.lease_until = job.lease_until.replace(tzinfo=UTC)
    if job.state == "running" and job.lease_until and job.lease_until > now():
        raise ValueError("Job is still running")
    if job.kind in ("transcript", "whisper") and any(
        other.payload.get("video_id") == job.payload.get("video_id")
        for other in session.scalars(
            select(Job).where(
                Job.kind == job.kind,
                Job.id != job.id,
                Job.state.in_(["pending", "retry", "running"]),
            )
        )
    ):
        # Two requests for the same video at once, possibly during a YouTube block.
        raise ValueError(
            "Un altro job sta già chiedendo i sottotitoli di questo video"
            if job.kind == "transcript"
            else "Un altro job Whisper è già in coda per questo video"
        )
    job.state, job.attempts, job.next_attempt_at = "pending", 0, now()
    job.lease_token = None
    if job.payload.get("probe"):
        # Asked by the user: a real attempt again, counted as usual if it fails.
        job.payload = {k: v for k, v in job.payload.items() if k != "probe"}
    if job.kind in ("transcript", "whisper"):
        # Asked by the user: captions run even during the pause after a YouTube block, and
        # either one fetches the text again for a video that has one (e.g. Whisper again
        # with whisper.vocabulary); the new text is kept only if not worse.
        job.payload = {**job.payload, "manual": True}


def reconcile(factory, cfg, index):
    # Check every expected point, not merely collection counts.
    from knowledge_rag.models import Chunk
    from knowledge_rag.vectors import point_id

    with factory.begin() as session:
        source_lock(session, "reconcile")
        for document in session.scalars(
            select(Document).where(
                Document.enabled.is_(True), Document.active_version_id.is_not(None)
            )
        ):
            ids = list(
                session.scalars(
                    select(Chunk.id).where(Chunk.version_id == document.active_version_id)
                )
            )
            expected = [point_id(cid, cfg.namespace) for cid in ids]
            found = set()
            if index.client.collection_exists(cfg.namespace):
                for start in range(0, len(expected), 100):
                    found.update(
                        str(p.id)
                        for p in index.client.retrieve(cfg.namespace, expected[start : start + 100])
                    )
            if set(expected) != found:
                queue_index(session, document.active_version_id, cfg.namespace, force=True)
        for manifest in session.scalars(select(Manifest)):
            version = session.get(Version, manifest.version_id)
            doc = session.get(Document, version.document_id)
            if not doc.enabled or doc.active_version_id != version.id:
                queue_index(session, version.id, manifest.namespace, "delete", force=True)


def enrich_step(factory, cfg, index):
    try:
        return enrich_pending(factory, cfg, index.provider, load_config(cfg))
    except Exception as exc:  # Enrichment is derived: never stop the worker for it.
        print("Enrichment failed:", safe_error(exc, cfg), flush=True)
        return {"enriched": 0, "stopped": "errore"}


def run_claimed(factory, cfg, claimed):
    """Execute a claimed job, renewing its lease while it runs (Whisper can take minutes)."""
    stop_heartbeat = threading.Event()

    def heartbeat():
        while not stop_heartbeat.wait(cfg.job_lease_seconds / 3):
            try:
                with factory.begin() as session:
                    job = session.get(Job, claimed["id"], with_for_update=True)
                    if job.lease_token != claimed["token"] or job.state != "running":
                        return
                    job.lease_until = now() + timedelta(seconds=cfg.job_lease_seconds)
            except Exception as exc:
                print("Job heartbeat failed:", safe_error(exc, cfg), flush=True)

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        note = execute_job(factory, cfg, claimed)
        finish_job(factory, cfg, claimed, note=note if isinstance(note, str) else None)
    except Exception as exc:
        print(f"Job {claimed['kind']} failed:", safe_error(exc, cfg), flush=True)
        finish_job(factory, cfg, claimed, exc)
    finally:
        stop_heartbeat.set()
        thread.join(timeout=2)


def whisper_paused_until(factory, cfg, current=None):
    """End of the pause after YouTube blocked an audio download, or None."""
    try:
        config = load_config(cfg)
    except Exception:
        config = {}  # a broken config.yaml must not stop the transcriber or the UI page
    pause = timedelta(hours=retry_settings(config)["cooldown_hours"])
    current = current or now()
    with factory() as session:
        latest = session.scalar(
            select(func.max(JobStep.created_at)).where(
                JobStep.detail.contains(WHISPER_BLOCKED), JobStep.created_at > current - pause
            )
        )
    return _aware(latest) + pause if latest else None


def whisper_stalled(factory, cfg, current=None):
    """True if Whisper jobs wait for over an hour and none started in that time.

    The main worker never runs them: without the transcriber service they wait forever.
    A pause after a blocked audio download (and the hour after it) is not a stall.
    """
    current = current or now()
    since = current - timedelta(hours=1)
    if whisper_paused_until(factory, cfg, current - timedelta(hours=1)):
        return False
    try:
        if not whisper_settings(load_config(cfg))["enabled"]:
            return False  # turned off on purpose: the queued jobs wait
    except Exception:
        pass
    with factory() as session:
        waiting_long = session.scalar(
            select(func.count())
            .select_from(Job)
            .where(
                Job.kind == "whisper",
                Job.state.in_(["pending", "retry"]),
                Job.next_attempt_at < since,  # runnable for over an hour
            )
        )
        started = session.scalar(
            select(func.count())
            .select_from(JobStep)
            .join(Job, Job.id == JobStep.job_id)
            .where(Job.kind == "whisper", JobStep.state == "started", JobStep.created_at >= since)
        )
        # A long transcription (CPU, long video) keeps its lease alive with the heartbeat.
        running = session.scalar(
            select(func.count())
            .select_from(Job)
            .where(
                Job.kind == "whisper",
                Job.state == "running",
                Job.lease_until > current,
            )
        )
        # Left "running" by a transcriber that stopped mid-job: the main worker never takes
        # it back, so it waits as the queued ones do.
        dead = session.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.kind == "whisper", Job.state == "running", Job.lease_until < since)
        )
    return bool(waiting_long or dead) and not started and not running


def transcriber(factory, cfg, once=False):
    """Loop of the optional GPU service: runs only Whisper jobs, one at a time.

    After YouTube blocks an audio download, no job is taken until the pause ends: the jobs
    wait without using their attempts and without asking YouTube.
    """
    off = None  # why nothing runs, logged once (not every 5 minutes)
    while True:
        try:
            enabled = whisper_settings(load_config(cfg))["enabled"]
            reason = "Whisper disattivato in config.yaml: nessun job eseguito"
        except Exception as exc:
            # Unreadable config.yaml: every job would fail on it and use its attempts.
            enabled = False
            reason = f"config.yaml non leggibile, Whisper in attesa: {type(exc).__name__}"
        if not enabled:
            # The jobs already queued wait (they run once it is turned on or fixed).
            if off != reason:
                print(reason, flush=True)
            off = reason
            if once:
                return
            time.sleep(300)
            continue
        off = None
        paused_until = whisper_paused_until(factory, cfg)
        if paused_until:
            print(f"Whisper in pausa fino a {paused_until.isoformat()}", flush=True)
            if once:
                return
            # Back as soon as the pause ends (at most 5 minutes: config changes are seen).
            time.sleep(max(1, min(300, (paused_until - now()).total_seconds())))
            continue
        claimed = claim_job(factory, cfg, only=("whisper",))
        if claimed:
            print(f"Whisper: video {claimed['payload'].get('video_id')}", flush=True)
            run_claimed(factory, cfg, claimed)
        if once:
            return
        if not claimed:
            time.sleep(15)


def scheduler(factory, cfg, once=False):
    """Periodic work, nothing else: it only queues jobs (the worker runs them, so a worker
    can be stopped or replaced without losing the schedule, and this one can be swapped for
    a cron/CI schedule running `knowledge-rag scheduler --once`)."""
    while True:
        if cfg.startup_sync:
            with factory.begin() as session:
                enqueue_sync(session, cfg)
        if once:
            return
        time.sleep(60)


def worker(factory, cfg, index, once=False):
    next_enrich = 0
    while True:
        claimed = claim_job(factory, cfg)
        if claimed:
            run_claimed(factory, cfg, claimed)
        indexed = pump_outbox(factory, cfg, index)
        if not claimed and not indexed and time.monotonic() >= next_enrich:
            result = enrich_step(factory, cfg, index)
            delay = (
                0 if result["enriched"] and not result["stopped"] else cfg.enrich_interval_seconds
            )
            next_enrich = time.monotonic() + delay
        if claimed or indexed:
            # Exports are derived and have their own retry command; never invalidate canonically saved data.
            try:
                with factory() as session:
                    export_all(session, cfg.export_dir)
            except OSError as exc:
                print("Export failed:", safe_error(exc, cfg), flush=True)
        if once:
            return
        if not claimed and not indexed:
            time.sleep(2)
