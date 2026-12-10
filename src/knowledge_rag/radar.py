"""Radar ingestion (feeds, newsletter issues, library) and LLM enrichment of news items."""

import logging
import uuid
from datetime import UTC, timedelta
from pathlib import Path

from sqlalchemy import and_, func, or_, select

from knowledge_rag.enrichment import (
    PROMPT_VERSION,
    EnrichmentError,
    parse_enrichment,
    prefilter,
    system_prompt,
    user_prompt,
)
from knowledge_rag.feeds import (
    clean_url,
    parse_feed,
    parse_library_note,
    parse_since,
    split_issue,
    strip_html,
)
from knowledge_rag.ingestion.web import fetch_public, read_external
from knowledge_rag.models import Document, Enrichment, Feed, Item, Version, now
from knowledge_rag.providers import BudgetExceeded, RetryableProviderError
from knowledge_rag.storage import save_document, source_lock

LIBRARY_SUFFIXES = {".md", ".txt"}
MAX_LIBRARY_BYTES = 5_000_000
# PDFs (books, papers) are larger; text beyond MAX_PDF_CHARS is not indexed.
MAX_PDF_BYTES = 100_000_000
MAX_PDF_CHARS = 2_000_000
MAX_ITEM_ATTEMPTS = 3
# Feeds with `fetch_article: true` whose entry has less text than this get the article page.
ARTICLE_MIN_CHARS = 500
MAX_ARTICLE_CHARS = 20_000


def pdf_pages(path, max_chars=MAX_PDF_CHARS):
    """Text of each PDF page as segments (empty for scans without a text layer)."""
    from pypdf import PdfReader

    # Font warnings ("fontTools is required ...") are frequent and not actionable here.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(path)
    pages, total = [], 0
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
            # NUL bytes and lone surrogates appear in some PDFs; PostgreSQL rejects both.
            text = text.replace("\x00", " ").encode("utf-8", "ignore").decode("utf-8")
            text = " ".join(text.split())
        except Exception:  # A single broken page must not lose the whole book.
            text = ""
        if text:
            pages.append({"text": text, "page": number})
            total += len(text)
        if total >= max_chars:
            break
    return pages


def _file_signature(path):
    stat = path.stat()
    return f"{stat.st_size}:{int(stat.st_mtime)}"


def _unchanged(factory, key, signature):
    """True if the file was already imported with the same size and modification time."""
    with factory() as session:
        document = session.scalar(select(Document).where(Document.source_key == key))
        if document is None or document.active_version_id is None:
            return False
        version = session.get(Version, document.active_version_id)
        return (version.metadata_json or {}).get("file_signature") == signature


def aware(value):
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def ensure_item(session, document, kind, key, **fields):
    """Create an item once; later calls keep its state and enrichment."""
    item = session.scalar(select(Item).where(Item.item_key == key))
    if item is None:
        item = Item(item_key=key, kind=kind, document_id=document.id, **fields)
        session.add(item)
        session.flush()
    return item


# --------------------------------------------------------------------------- RSS feeds
def sync_feeds(factory, cfg, config, fetch=fetch_public, enqueue=None, read=read_external):
    """Read every configured feed; new entries become documents/items or issue jobs."""
    errors = []
    for spec in config.get("feeds", []) or []:
        if not spec.get("enabled", True) or not spec.get("url"):
            continue
        url, name = spec["url"], spec.get("name") or spec["url"]
        with factory.begin() as session:
            source_lock(session, f"feed:{url}")
            feed = session.scalar(select(Feed).where(Feed.url == url))
            if feed is None:
                feed = Feed(url=url, name=name, kind=spec.get("format", "rss"))
                session.add(feed)
                session.flush()
            feed.name = name
            feed_id, checked = feed.id, aware(feed.last_checked_at)
        try:
            body, _, _ = fetch(url, max_bytes=3_000_000)
            entries = parse_feed(body)
        except Exception as exc:  # One broken feed must not stop the others.
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
            with factory.begin() as session:
                session.get(Feed, feed_id).last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
            continue
        since = parse_since(spec.get("since"))
        cutoff = since or (now() - timedelta(days=config.get("initial_days", 30)))
        if checked and not since:
            cutoff = min(cutoff, checked - timedelta(days=2))
        limit = spec.get("max_items", 100)
        for entry in entries[:limit]:
            published = entry["published_at"]
            if published and published < cutoff:
                continue
            if spec.get("format") == "tldr":
                with factory.begin() as session:
                    enqueue(
                        session,
                        "newsletter_issue",
                        {
                            "feed_id": str(feed_id),
                            "url": entry["link"],
                            "title": entry["title"],
                            "published_at": published.isoformat() if published else None,
                        },
                        f"issue:{entry['link']}",
                    )
                continue
            save_feed_entry(
                factory, cfg, feed_id, name, entry, spec.get("fetch_article", False), read
            )
        with factory.begin() as session:
            feed = session.get(Feed, feed_id)
            feed.last_checked_at, feed.last_error = now(), None
    return errors


def save_feed_entry(
    factory, cfg, feed_id, feed_name, entry, fetch_article=False, read=read_external
):
    body = strip_html(entry.get("content") or entry.get("summary") or "")
    link = clean_url(entry["link"])
    key = f"rss:{entry['guid']}"
    if fetch_article and len(body) < ARTICLE_MIN_CHARS:
        # Title-only feeds (e.g. Hugging Face blog): read the article once, when it is new.
        # Later syncs leave it alone, otherwise the short feed text would replace the article.
        with factory() as session:
            if session.scalar(select(Document.id).where(Document.source_key == key)):
                return
        try:
            body = read(link)["text"][:MAX_ARTICLE_CHARS] or body
        except Exception as exc:  # Keep the short entry; enrichment may still filter it.
            print(f"Articolo non letto ({feed_name}): {link}: {type(exc).__name__}")
    text = f"{entry['title']}\n\n{body}".strip()
    data = {
        "source_key": key,
        "source_type": "rss_article",
        "title": entry["title"],
        "url": link,
        "text": text,
        "metadata": {
            "feed": feed_name,
            "published_at": entry["published_at"].isoformat() if entry["published_at"] else None,
            "categories": entry.get("categories", []),
            "tags": [feed_name],
            "language": "unknown",
        },
    }
    with factory.begin() as session:
        document, _ = save_document(session, cfg, data)
        ensure_item(
            session,
            document,
            "article",
            f"doc:{document.id}",
            feed_id=feed_id,
            title=entry["title"],
            url=link,
            source_name=feed_name,
            published_at=entry["published_at"],
            metadata_json={"categories": entry.get("categories", [])},
        )


def process_issue(factory, cfg, payload, fetch=fetch_public):
    """Fetch one newsletter issue page and split it into story items."""
    feed_id = uuid.UUID(payload["feed_id"])
    with factory() as session:
        feed = session.get(Feed, feed_id)
        feed_name = feed.name if feed else "Newsletter"
    body, final_url, _ = fetch(payload["url"], max_bytes=3_000_000)
    stories = split_issue(body.decode("utf-8", errors="replace"))
    if not stories:
        raise ValueError("No stories found in newsletter issue (page layout changed?)")
    published = parse_since(payload.get("published_at"))
    text = "\n\n".join(
        f"## {story['title']}\n{story['summary']}\nLink: {story['url']}" for story in stories
    )
    data = {
        "source_key": f"newsletter:{payload['url']}",
        "source_type": "newsletter_issue",
        "title": f"{feed_name} — {payload.get('title') or final_url}",
        "url": final_url,
        "text": text,
        "metadata": {
            "feed": feed_name,
            "published_at": published.isoformat() if published else None,
            "tags": [feed_name],
            "language": "en",
            "story_count": len(stories),
        },
    }
    with factory.begin() as session:
        document, _ = save_document(session, cfg, data)
        for position, story in enumerate(stories):
            ensure_item(
                session,
                document,
                "newsletter_story",
                f"story:{payload['url']}:{story['url'] or position}",
                feed_id=feed_id if feed else None,
                position=position,
                title=story["title"],
                url=story["url"],
                text=f"{story['title']}\n\n{story['summary']}",
                source_name=feed_name,
                published_at=published,
                metadata_json={"section": story["section"], "read_minutes": story["read_minutes"]},
            )
    return len(stories)


# ----------------------------------------------------------------------- library folder
def import_library(factory, cfg, config):
    """Import the personal library as searchable reference documents (never billed)."""
    spec = config.get("library") or {}
    if not spec.get("enabled", False):
        return {"imported": 0, "skipped": 0}
    root = Path(spec.get("path") or cfg.library_dir)
    if not root.is_dir():
        raise ValueError(f"Library folder not found: {root} (check LIBRARY_HOST_DIR in .env)")
    excluded = {part.casefold() for part in spec.get("exclude_dirs", [])}
    imported = skipped = unchanged = 0
    problems = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or any(p.casefold() in excluded for p in relative.parts[:-1]):
            continue
        suffix, size = path.suffix.casefold(), path.stat().st_size
        is_pdf = suffix == ".pdf"
        if not (
            (suffix in LIBRARY_SUFFIXES and size <= MAX_LIBRARY_BYTES)
            or (is_pdf and size <= MAX_PDF_BYTES)
        ):
            skipped += 1
            continue
        key = f"library:{relative.as_posix()}"
        segments = None
        if is_pdf:
            signature = _file_signature(path)
            # Extracting a book takes seconds: skip it when the file did not change.
            if _unchanged(factory, key, signature):
                unchanged += 1
                continue
            try:
                segments = pdf_pages(path)
            except Exception as exc:  # Encrypted or damaged PDF: report it, keep going.
                problems.append(f"{relative.as_posix()}: {type(exc).__name__}")
                skipped += 1
                continue
            if not segments:
                problems.append(f"{relative.as_posix()}: nessun testo (scansione?)")
                skipped += 1
                continue
            text = "\n\n".join(s["text"] for s in segments)
            meta = {"title": "", "url": "", "published_at": None}
        else:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if not text.strip():
                skipped += 1
                continue
            meta = parse_library_note(text)
        folders = list(relative.parts[:-1])
        data = {
            "source_key": key,
            "source_type": "library_pdf" if is_pdf else "library_note",
            "title": meta["title"] or path.stem,
            "url": meta["url"],
            "text": text,
            "metadata": {
                "tags": folders,
                "library_path": relative.as_posix(),
                # Only an explicit 'data' header is a source date; file times are not.
                "published_at": meta["published_at"].isoformat() if meta["published_at"] else None,
                "date_known": meta["published_at"] is not None,
                "language": "unknown",
            },
        }
        if segments:
            data["segments"] = segments
            data["metadata"]["file_signature"] = signature
            data["metadata"]["pages"] = len(segments)
        try:
            with factory.begin() as session:
                document, _ = save_document(session, cfg, data)
                ensure_item(
                    session,
                    document,
                    "library",
                    f"doc:{document.id}",
                    title=data["title"],
                    url=meta["url"],
                    source_name="Biblioteca: " + ("/".join(folders) or "radice"),
                    published_at=meta["published_at"],
                    state="reference",
                    metadata_json={"tags": folders},
                )
        except Exception as exc:  # One unreadable file must not stop the rest of the library.
            problems.append(f"{relative.as_posix()}: {type(exc).__name__}: {str(exc)[:120]}")
            skipped += 1
            continue
        imported += 1
    for problem in problems:
        print(f"Biblioteca, file non importato: {problem}")
    return {"imported": imported, "skipped": skipped, "unchanged": unchanged, "problems": problems}


# ------------------------------------------------------------------------- enrichment
def item_text(session, item):
    if item.text:
        return item.text, None
    document = session.get(Document, item.document_id)
    if not document or not document.active_version_id:
        return "", None
    version = session.get(Version, document.active_version_id)
    return version.corrected_text, version.id


def _still_same(session, item_id, text, version_id):
    """The item, locked, if it still waits with the text just analysed; else None.

    The transcriber (another service) may put the item back in the queue with a new text
    while the model reads the old one: that newer state must not be overwritten."""
    item = session.get(Item, item_id, with_for_update=True, populate_existing=True)
    if item is None or item.state != "new":
        return None
    if item.text:  # its own text (description, story): compared as such
        return item if (item.text, None) == (text, version_id) else None
    # The document's text: the same version, without loading it again.
    active = session.scalar(
        select(Document.active_version_id).where(Document.id == item.document_id)
    )
    return item if active == version_id else None


def enrich_pending(factory, cfg, providers, config, limit=None):
    """Enrich new items, most recent first. Stops cleanly when the budget is reached."""
    if not providers.llm_enabled:
        return {"enriched": 0, "stopped": "LLM non configurato"}
    settings = config.get("enrichment") or {}
    if not settings.get("enabled", True):
        return {"enriched": 0, "stopped": "arricchimento disabilitato"}
    interests = config.get("interests") or {}
    min_chars = settings.get("min_chars", 80)
    limit = limit or cfg.enrich_batch
    with factory() as session:
        ids = list(
            session.scalars(
                select(Item.id)
                .where(Item.state == "new", Item.attempts < MAX_ITEM_ATTEMPTS)
                .order_by(Item.published_at.desc().nulls_last(), Item.first_seen_at.desc())
                .limit(limit)
            )
        )
    enriched, stopped = 0, None
    for item_id in ids:
        with factory() as session:
            item = session.get(Item, item_id)
            text, version_id = item_text(session, item)
            data = {
                "kind": item.kind,
                "title": item.title,
                "text": text,
                "source": item.source_name,
                "url": item.url,
                "published_at": aware(item.published_at).date().isoformat()
                if item.published_at
                else None,
            }
        keep, reason = prefilter(data, interests, min_chars)
        if not keep:
            with factory.begin() as session:
                item = _still_same(session, item_id, text, version_id)
                if item is None:
                    continue  # its text changed meanwhile: analysed again next round
                latest = session.scalar(
                    select(Enrichment)
                    .where(Enrichment.item_id == item_id)
                    .order_by(Enrichment.created_at.desc())
                    .limit(1)
                )
                # The analysis shown (the latest) was made on another text, and the new
                # one is only too short to analyse: kept. An excluded keyword (or none of
                # interest) filters the item whatever was analysed before.
                analysed = (
                    latest is not None
                    and latest.version_id != version_id
                    and reason.startswith("testo troppo breve")
                    and not rejected_before(item)  # that analysis was already filtered out
                )
                # Analysed again because its text changed (transcript arrived) but filtered
                # now: keep the previous analysis, so that the Radar and the weekly digest
                # agree on the item. The same text filtered (e.g. new interests): filtered.
                item.state = "enriched" if analysed else "filtered"
                item.last_error = None if analysed else reason
                _analysed_again(item)
            continue
        try:
            output = providers.complete(
                system_prompt(interests),
                user_prompt(data),
                max_tokens=settings.get("max_output_tokens", 700),
                purpose="enrichment",
            )
            value = parse_enrichment(output, text)
        except BudgetExceeded as exc:
            stopped = str(exc)
            break
        except RetryableProviderError as exc:
            # Provider temporarily unavailable: leave the item queued and stop this batch.
            stopped = str(exc)
            break
        except Exception as exc:
            with factory.begin() as session:
                item = _still_same(session, item_id, text, version_id)
                if item is None:
                    continue  # the failure was on a text no longer current
                item.attempts += 1
                item.last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
                if isinstance(exc, EnrichmentError) or item.attempts >= MAX_ITEM_ATTEMPTS:
                    item.state = "error"
            continue
        with factory.begin() as session:
            item = _still_same(session, item_id, text, version_id)
            if item is None:
                continue  # a new text arrived during the analysis: analysed again next round
            exists = session.scalar(
                select(Enrichment).where(
                    Enrichment.item_id == item_id,
                    Enrichment.prompt_version == PROMPT_VERSION,
                    Enrichment.model == cfg.llm_model,
                )
            )
            if exists is None:
                session.add(
                    Enrichment(
                        item_id=item_id,
                        version_id=version_id,
                        model=cfg.llm_model,
                        prompt_version=PROMPT_VERSION,
                        **value,
                    )
                )
            else:
                # Analysed again (e.g. the transcript arrived after a description-only
                # analysis): the new reading replaces the old one.
                exists.version_id = version_id
                exists.created_at = now()
                for field, field_value in value.items():
                    setattr(exists, field, field_value)
            item.state, item.last_error = "enriched", None
            _analysed_again(item)
        enriched += 1
    return {"enriched": enriched, "stopped": stopped}


FILTERED_BEFORE = "filtered_before"


def rejected_before(item):
    """Put back in the queue after a filter, not analysed since: its latest analysis is one
    already rejected, shown neither in the Radar nor in the weekly digest."""
    return bool((item.metadata_json or {}).get(FILTERED_BEFORE))


def _analysed_again(item):
    """The item has a fresh decision: the mark of a past filter no longer applies."""
    if FILTERED_BEFORE in (item.metadata_json or {}):
        item.metadata_json = {k: v for k, v in item.metadata_json.items() if k != FILTERED_BEFORE}


def requeue_item(item):
    """Put an item back in the analysis queue (new text, new interests)."""
    if item.state == "filtered":
        # Until analysed again its latest analysis is one already rejected: the weekly
        # digest must not bring it back meanwhile.
        item.metadata_json = {**(item.metadata_json or {}), FILTERED_BEFORE: True}
    item.state, item.attempts, item.last_error = "new", 0, None


def reset_items(session, states=("error", "filtered")):
    """Explicitly put errored/filtered items back in the queue (e.g. after changing interests)."""
    count = 0
    for item in session.scalars(select(Item).where(Item.state.in_(list(states)))):
        requeue_item(item)
        count += 1
    return count


def radar_rows(session, days=7, min_relevance=0.0, kinds=None, include_unenriched=False):
    """Items of the period with their latest enrichment, most relevant first."""
    start = now() - timedelta(days=days)
    query = (
        select(Item, Enrichment)
        .outerjoin(Enrichment, Enrichment.item_id == Item.id)
        .where(
            or_(
                Item.published_at >= start,
                and_(Item.published_at.is_(None), Item.first_seen_at >= start),
            ),
            Item.kind != "library",
        )
    )
    if kinds:
        query = query.where(Item.kind.in_(kinds))
    if not include_unenriched:
        # A filtered item may keep an older analysis (e.g. same text, new interests): out,
        # as in the weekly digest.
        query = query.where(Enrichment.id.is_not(None), Item.state != "filtered")
    latest = {}
    for item, enrichment in session.execute(query).all():
        # Several analyses per item (another model or prompt version): keep the latest only.
        kept = latest.get(item.id)
        if kept is None or (
            enrichment is not None
            and (kept[1] is None or aware(enrichment.created_at) > aware(kept[1].created_at))
        ):
            latest[item.id] = (item, enrichment)
    # Relevance is filtered on the latest analysis, not on an older one.
    rows = [
        row
        for row in latest.values()
        if row[1] is None or row[1].relevance >= min_relevance or include_unenriched
    ]
    if not include_unenriched:
        rows = [row for row in rows if not rejected_before(row[0])]
    rows.sort(
        key=lambda r: (
            -(r[1].relevance if r[1] else -1),
            -(aware(r[0].published_at or r[0].first_seen_at).timestamp()),
        )
    )
    return rows


def item_counts(session):
    return dict(session.execute(select(Item.state, func.count()).group_by(Item.state)).all())
