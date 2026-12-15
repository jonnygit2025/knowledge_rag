"""Weekly radar: group items into events, explain them, write the digest and send it.

Flow for one ISO week (Monday–Sunday, Europe/Rome):
1. candidates: enriched items of the week above `digest.min_relevance`;
2. one LLM call groups them into events (recent events can be continued, same slug);
3. primary sources (GitHub README, original article) are fetched and archived;
4. one LLM call per event writes the explanation, with numbered citations;
5. the digest and one folder per event are written under RADAR_DIR as Markdown.

Every LLM call goes through `Providers.complete`: budget-capped and cached by input, so
re-running the same week with the same data costs nothing and produces the same files.
"""

import logging
import os
import re
import smtplib
import tempfile
import uuid
from datetime import timedelta
from email.message import EmailMessage
from html import escape
from pathlib import Path

from sqlalchemy import and_, delete, or_, select

from knowledge_rag.enrichment import EnrichmentError
from knowledge_rag.events import (
    EXPLAIN_PROMPT_VERSION,
    explain_system_prompt,
    explain_user_prompt,
    group_system_prompt,
    group_user_prompt,
    parse_explanation,
    parse_groups,
    parse_week,
    render_digest,
    render_event,
    render_source,
    slugify,
    week_bounds,
    week_label,
    week_title,
)
from knowledge_rag.ingestion.web import read_external
from knowledge_rag.models import (
    Digest,
    Document,
    Enrichment,
    Event,
    EventItem,
    Feed,
    Item,
    Notification,
    Version,
    now,
)
from knowledge_rag.processing import fingerprint
from knowledge_rag.providers import BudgetExceeded, ProviderCallFailed, RetryableProviderError
from knowledge_rag.radar import aware, item_text, rejected_before
from knowledge_rag.storage import save_document

log = logging.getLogger(__name__)

DEFAULTS = {
    "min_relevance": 0.5,
    "max_candidates": 150,
    "max_events": 10,
    "max_others": 10,
    "max_external_sources": 3,
    "model": None,
    "group_max_tokens": 3000,
    "explain_max_tokens": 4000,
}
GITHUB_REPO = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/?$")
# A GitHub release: an entry of a ".../releases.atom" feed or a ".../releases/..." page.
GITHUB_RELEASES_FEED = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/releases\.atom$")
GITHUB_RELEASE_PAGE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/releases/")
# A version with a pre-release suffix, at the start of the title or tag: "v0.40.22-rc2",
# "v5.0.0rc1", "1.2.0-beta", "2.1.dev0". Model names later in the title do not count.
PRE_RELEASE = re.compile(
    r"^\s*v?\d+(?:\.\d+)*[-.]?(?:rc|alpha|beta|dev|pre(?:view)?)[-.]?\d*(?![a-z])",
    re.IGNORECASE,
)


def configured_feed_urls(config):
    """URLs of the feeds enabled in config.yaml; None when the config lists no feeds at all."""
    if not isinstance(config, dict) or "feeds" not in config:
        return None
    return frozenset(
        spec["url"]
        for spec in config.get("feeds") or []
        if spec.get("enabled", True) and spec.get("url")
    )


def digest_settings(config):
    settings = {**DEFAULTS, **((config or {}).get("digest") or {})}
    settings["feed_urls"] = configured_feed_urls(config)
    return settings


# --------------------------------------------------------------------------- candidates
def _latest_enrichments(session, item_ids):
    latest = {}
    for enrichment in session.scalars(
        select(Enrichment).where(Enrichment.item_id.in_(item_ids)).order_by(Enrichment.created_at)
    ):
        latest[enrichment.item_id] = enrichment
    return latest


def is_release(item, feed_url):
    """An entry of a GitHub releases feed, or a link to a GitHub release page."""
    url = re.split(r"[?#]", item.url or "", maxsplit=1)[0]
    return bool(GITHUB_RELEASES_FEED.match(feed_url or "") or GITHUB_RELEASE_PAGE.match(url))


def is_pre_release(item, feed_url):
    """A GitHub pre-release (rc, alpha, beta, dev, preview): only for release items."""
    if not is_release(item, feed_url):
        return False
    url = re.split(r"[?#]", item.url or "", maxsplit=1)[0]
    tag = url.rstrip("/").rsplit("/", 1)[-1] if GITHUB_RELEASE_PAGE.match(url) else ""
    return bool(PRE_RELEASE.search(item.title or "") or PRE_RELEASE.search(tag))


def _release_key(item, feed_url):
    # The same release listed twice: same feed (or repository) and same release URL. Titles
    # repeat across different releases ("Release", "Nightly", "v0.40.22" for its rc1 too),
    # so the title is used only when the item has no URL. Other items are never merged.
    if not is_release(item, feed_url):
        return None
    url = re.split(r"[?#]", item.url or "", maxsplit=1)[0].rstrip("/")
    scope = str(item.feed_id) if item.feed_id else url.split("/releases/")[0]
    if url:
        return (scope, url)
    title = " ".join(re.sub(r"[^\w]+", " ", (item.title or "").casefold()).split())
    return (scope, title) if title else None


def week_items(session, week, feed_urls=None):
    """Analysed, non-library items dated inside the week, with their latest enrichment.

    An item waiting to be analysed again ("new", e.g. its transcript arrived) or whose new
    analysis failed ("error") keeps its previous analysis instead of leaving the digest;
    not one put back in the queue after being filtered.
    Left out: GitHub pre-releases, the same GitHub release listed twice by its feed (the most
    relevant, then the most recent, stays) and, when `feed_urls` is given, items of feeds no
    longer configured. Items without a feed (videos, e-mail newsletters) are always kept.
    """
    start, end = week_bounds(week)
    query = (
        select(Item, Feed.url)
        .outerjoin(Feed, Feed.id == Item.feed_id)
        .where(
            Item.state.in_(["enriched", "new", "error"]),
            Item.kind != "library",
            or_(
                and_(Item.published_at >= start, Item.published_at < end),
                and_(
                    Item.published_at.is_(None),
                    Item.first_seen_at >= start,
                    Item.first_seen_at < end,
                ),
            ),
        )
    )
    if feed_urls is not None:
        query = query.where(or_(Item.feed_id.is_(None), Feed.url.in_(feed_urls)))
    found = session.execute(query).all()
    feed_urls_by_item = {item.id: feed_url for item, feed_url in found}
    items = [item for item, feed_url in found if not is_pre_release(item, feed_url)]
    latest = _latest_enrichments(session, [i.id for i in items]) if items else {}
    rows = [
        (item, latest[item.id])
        for item in items
        if item.id in latest
        # Put back in the queue after a filter (waiting, or its new analysis failed): its
        # analysis was already rejected.
        and not rejected_before(item)
    ]
    rows.sort(
        key=lambda r: (-r[1].relevance, -aware(r[0].published_at or r[0].first_seen_at).timestamp())
    )
    seen = set()
    unique = []
    for row in rows:
        key = _release_key(row[0], feed_urls_by_item[row[0].id])
        if key is None or key not in seen:
            seen.add(key)
            unique.append(row)
    return unique


def candidates(session, week, settings):
    rows = [
        r
        for r in week_items(session, week, settings.get("feed_urls"))
        if r[1].relevance >= settings["min_relevance"]
    ]
    return rows[: settings["max_candidates"]]


def _recent_events(session, week):
    # The week itself and the three before it: a story that continues keeps its slug.
    monday = parse_week(week)
    weeks = [week_label(monday - timedelta(days=7 * n)) for n in range(4)]
    return session.scalars(
        select(Event).where(Event.last_week.in_(weeks)).order_by(Event.updated_at.desc())
    ).all()[:60]


# ----------------------------------------------------------------------------- grouping
def group_week(factory, cfg, providers, config, week):
    """Assign the week's candidate items to events. Returns the number of events."""
    settings = digest_settings(config)
    with factory() as session:
        rows = candidates(session, week, settings)
        recent = [{"slug": e.slug, "title": e.title} for e in _recent_events(session, week)]
        data = [
            {
                "id": item.id,
                "title": item.title,
                "source": item.source_name,
                "summary": enrichment.summary,
                "relevance": enrichment.relevance,
                "main_entity": enrichment.main_entity,
            }
            for item, enrichment in rows
        ]
    if not data:
        groups = []
    else:
        output = providers.complete(
            group_system_prompt(settings["max_events"]),
            group_user_prompt(data, recent),
            max_tokens=settings["group_max_tokens"],
            purpose="event_grouping",
            model=settings["model"],
            # An unparsable answer must not stay cached: re-running the digest asks again.
            validate=lambda text: parse_groups(text, len(data)),
        )
        groups = parse_groups(output, len(data))
    with factory.begin() as session:
        # Regrouping a week replaces its memberships; events of other weeks are untouched.
        previous = set(session.scalars(select(EventItem.event_id).where(EventItem.week == week)))
        session.execute(delete(EventItem).where(EventItem.week == week))
        for rank, group in enumerate(groups):
            event = session.scalar(select(Event).where(Event.slug == group["slug"]))
            if event is not None and event.slug not in {e["slug"] for e in recent}:
                # Same slug as an old, unrelated event: keep them apart.
                group["slug"] = slugify(f"{group['slug']}-{week}")
                event = session.scalar(select(Event).where(Event.slug == group["slug"]))
            if event is None:
                event = Event(
                    slug=group["slug"], title=group["title"], first_week=week, last_week=week
                )
                session.add(event)
                session.flush()
            event.last_week = max(event.last_week, week)
            event.updated_at = now()
            for number in group["items"]:
                session.merge(
                    EventItem(
                        item_id=data[number - 1]["id"], event_id=event.id, week=week, rank=rank
                    )
                )
        session.flush()
        for event_id in previous:
            event = session.get(Event, event_id)
            has_items = session.scalar(
                select(EventItem.item_id).where(EventItem.event_id == event_id).limit(1)
            )
            if event is not None and has_items is None:
                session.delete(event)  # an event that only existed in the replaced grouping
    return len(groups)


def week_events(session, week):
    """Events of the week in the model's order."""
    ranks = {}
    for row in session.execute(
        select(EventItem.event_id, EventItem.rank).where(EventItem.week == week)
    ):
        ranks[row.event_id] = min(ranks.get(row.event_id, row.rank), row.rank)
    events = [session.get(Event, event_id) for event_id in ranks]
    return sorted(events, key=lambda e: ranks[e.id])


# ------------------------------------------------------------------------------ sources
def event_sources(session, event):
    """Numbered sources of an event: its items (all weeks), then archived primary sources."""
    rows = session.execute(
        select(Item, EventItem.week)
        .join(EventItem, EventItem.item_id == Item.id)
        .where(EventItem.event_id == event.id)
        .order_by(Item.published_at.nulls_last(), Item.first_seen_at)
    ).all()
    items = [item for item, _ in rows]
    latest = _latest_enrichments(session, [i.id for i in items]) if items else {}
    sources = []
    for item, item_week in rows:
        text, _ = item_text(session, item)
        feed = session.get(Feed, item.feed_id) if item.feed_id else None
        sources.append(
            {
                "title": item.title,
                "source": item.source_name,
                "url": item.url,
                "date": aware(item.published_at) if item.published_at else None,
                "text": text or item.title,
                "summary": latest[item.id].summary if item.id in latest else "",
                "document_id": str(item.document_id),
                # Provenance for the report's source categories (not part of the prompt).
                "kind": item.kind,
                "feed_url": feed.url if feed else "",
                "feed_kind": feed.kind if feed else "",
                "week": item_week,
            }
        )
    for extra in event.sources or []:
        document = session.get(Document, uuid.UUID(extra["document_id"]))
        if document is None or not document.enabled or document.active_version_id is None:
            continue
        version = session.get(Version, document.active_version_id)
        sources.append(
            {
                "title": document.title,
                "source": "Fonte primaria",
                "url": extra.get("url") or document.url,
                "date": None,
                "text": version.corrected_text,
                "summary": "",
                "document_id": str(document.id),
                "kind": "primary",
                "feed_url": "",
                "feed_kind": "",
                "week": None,  # attached to the event, not to a week
            }
        )
    return sources


def primary_urls(session, event, limit):
    """GitHub repositories named by the items, then the stories' original articles."""
    items = session.scalars(
        select(Item)
        .join(EventItem, EventItem.item_id == Item.id)
        .where(EventItem.event_id == event.id)
    ).all()
    latest = _latest_enrichments(session, [i.id for i in items]) if items else {}
    repos, articles = [], []
    for item in items:
        for entity in latest[item.id].entities if item.id in latest else []:
            url = (entity.get("url") or "").split("?")[0].rstrip("/")
            if url and GITHUB_REPO.match(url + "/"):
                repos.append(url)
        url = re.split(r"[?#]", item.url or "", maxsplit=1)[0].rstrip("/")
        if GITHUB_REPO.match(url + "/"):
            repos.append(url)
        elif item.kind == "newsletter_story" and url:
            articles.append(item.url)
    known = {s.get("url") for s in event.sources or []}
    urls = [u for u in dict.fromkeys(repos + articles) if u not in known]
    return urls[: max(0, limit - len(event.sources or []))]


def fetch_primary_sources(factory, cfg, event_id, limit, read=read_external):
    """Archive README/article pages as documents and attach them to the event."""
    with factory() as session:
        urls = primary_urls(session, session.get(Event, event_id), limit)
    for url in urls:
        try:
            data = read(url)
        except Exception as exc:  # A missing page must not block the explanation.
            print(f"Primary source skipped {url}: {type(exc).__name__}", flush=True)
            continue
        with factory.begin() as session:
            document, _ = save_document(session, cfg, data)
            event = session.get(Event, event_id)
            event.sources = [*(event.sources or []), {"url": url, "document_id": str(document.id)}]


# --------------------------------------------------------------------------- explanation
def explanation_key(model, title, sources, prompt_version=EXPLAIN_PROMPT_VERSION):
    """Fingerprint of an explanation's input: same key, same sources and numbering."""
    return fingerprint([prompt_version, model, title, [(s["title"], s["text"]) for s in sources]])


def explanation_is_current(event, model, sources):
    """The stored explanation was written from exactly these numbered sources."""
    return event.state == "explained" and event.input_hash == explanation_key(
        model, event.title, sources
    )


def explanation_matches_sources(event, sources, fallback_models=()):
    """The stored explanation was written from exactly these numbered sources, by any model.

    For showing an explanation (report), not for deciding whether to write it again
    (`explanation_is_current`): a later change of LLM_MODEL must not hide past ones. The key
    is rebuilt with the model and prompt version saved with the explanation; rows without a
    saved model try `fallback_models` (e.g. the digest's model, then the current one).
    """
    if event.state != "explained" or not event.input_hash:
        return False
    # "" is a valid model name (no LLM configured): only None means "not saved".
    models = [event.model] if event.model is not None else fallback_models
    models = [m for m in models if m is not None]
    version = event.prompt_version or EXPLAIN_PROMPT_VERSION
    return any(
        event.input_hash == explanation_key(model, event.title, sources, version)
        for model in dict.fromkeys(models)
    )


def explain_event(factory, cfg, providers, config, event_id, read=read_external):
    """Write or refresh the explanation when the event's sources changed."""
    settings = digest_settings(config)
    model = settings["model"] or cfg.llm_model
    fetch_primary_sources(factory, cfg, event_id, settings["max_external_sources"], read)
    with factory() as session:
        event = session.get(Event, event_id)
        sources = event_sources(session, event)
        title = event.title
        key = explanation_key(model, title, sources)
        if explanation_is_current(event, model, sources):
            return "unchanged"
    try:
        output = providers.complete(
            explain_system_prompt(),
            explain_user_prompt(title, sources),
            max_tokens=settings["explain_max_tokens"],
            purpose="event_explanation",
            model=model,
        )
        explanation = parse_explanation(output, len(sources))
    except (BudgetExceeded, RetryableProviderError):
        raise
    except (EnrichmentError, RuntimeError, ValueError) as exc:
        with factory.begin() as session:
            event = session.get(Event, event_id)
            event.state, event.last_error = "error", f"{type(exc).__name__}: {str(exc)[:500]}"
        return "error"
    with factory.begin() as session:
        event = session.get(Event, event_id)
        event.explanation, event.input_hash = explanation, key
        event.model, event.prompt_version = model, EXPLAIN_PROMPT_VERSION
        event.state, event.last_error, event.updated_at = "explained", None, now()
    return "explained"


# -------------------------------------------------------------------------------- files
def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    descriptor, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def _event_view(session, event):
    weeks = sorted(
        set(session.scalars(select(EventItem.week).where(EventItem.event_id == event.id)))
    )
    return {
        "slug": event.slug,
        "title": event.title,
        "weeks": weeks or [event.first_week],
        "model": event.model,
        "explanation": event.explanation or {},
    }


def export_event(session, root, event):
    sources = event_sources(session, event)
    files = []
    for number, source in enumerate(sources, 1):
        name = f"sources/{number:02d}-{slugify(source['title'], 40)}.md"
        _write(root / "events" / event.slug / name, render_source(source))
        files.append(name)
    _write(
        root / "events" / event.slug / "EVENT.md",
        render_event(_event_view(session, event), sources, files),
    )
    return len(sources)


def render_readme(digests):
    lines = [
        "# Radar delle novità",
        "",
        "Ogni settimana: un digest con le novità principali e, per ogni novità, una cartella "
        "con spiegazione (`EVENT.md`) e testi delle fonti (`sources/`).",
        "",
        "## Come usarlo",
        "",
        "- Leggi l'ultimo digest qui sotto.",
        "- Apri `events/<evento>/EVENT.md` per i dettagli e le fonti citate.",
        "- Con Claude Code, dalla radice del repository: _«leggi radar/events/<evento>/EVENT.md "
        "e spiegami come installarlo e provarlo»_.",
        "",
        "## Digest",
        "",
    ]
    lines += [f"- [{week_title(w)}](digests/{w}.md)" for w in sorted(digests, reverse=True)]
    lines += ["", "_File generati automaticamente: non modificarli a mano._", ""]
    return "\n".join(lines)


def export_radar(session, root):
    root = Path(root)
    for event in session.scalars(select(Event)):
        export_event(session, root, event)
    weeks = []
    for digest in session.scalars(select(Digest)):
        _write(root / "digests" / f"{digest.week}.md", digest.content)
        weeks.append(digest.week)
    _write(root / "README.md", render_readme(weeks))


# ------------------------------------------------------------------------------- digest
def digest_content(session, week, settings):
    events = week_events(session, week)
    grouped = set(session.scalars(select(EventItem.item_id).where(EventItem.week == week)))
    others = [
        {"title": item.title, "url": item.url, "source": item.source_name, "summary": e.summary}
        for item, e in candidates(session, week, settings)
        if item.id not in grouped
    ][: settings["max_others"]]
    views = []
    for event in events:
        view = _event_view(session, event)
        view["source_count"] = len(event_sources(session, event))
        views.append(view)
    content = render_digest(week, views, others, lambda slug: f"../events/{slug}/EVENT.md")
    return content, [e.slug for e in events]


def build_week(factory, cfg, providers, config, week, read=read_external):
    """Group, explain and render one week. Safe to re-run: unchanged work is not paid again."""
    settings = digest_settings(config)
    report = {"week": week, "events": 0, "explained": 0, "errors": 0, "stopped": None}
    try:
        report["events"] = group_week(factory, cfg, providers, config, week)
    except (BudgetExceeded, RetryableProviderError) as exc:
        report["stopped"] = str(exc)
    except EnrichmentError as exc:
        report["stopped"] = f"raggruppamento non valido: {exc}"
    except ProviderCallFailed as exc:
        # Failed before (or invalid at every attempt): the digest is still written, the
        # request waits for an explicit review of provider_calls.
        report["stopped"] = f"raggruppamento bloccato, verificare provider_calls: {exc}"
    with factory() as session:
        event_ids = [e.id for e in week_events(session, week)]
    for event_id in event_ids:
        if report["stopped"]:
            break
        try:
            result = explain_event(factory, cfg, providers, config, event_id, read)
        except (BudgetExceeded, RetryableProviderError) as exc:
            report["stopped"] = str(exc)
            break
        report["explained"] += result == "explained"
        report["errors"] += result == "error"
    with factory.begin() as session:
        content, slugs = digest_content(session, week, settings)
        digest = session.scalar(select(Digest).where(Digest.week == week))
        if digest is None:
            digest = Digest(week=week, content=content, event_slugs=slugs)
            session.add(digest)
        digest.content, digest.event_slugs = content, slugs
        digest.model, digest.updated_at = settings["model"] or cfg.llm_model, now()
    with factory() as session:
        export_radar(session, cfg.radar_dir)
    return report


# -------------------------------------------------------------------------------- email
def public_link(cfg, path):
    base = cfg.radar_public_url.rstrip("/")
    return f"{base}/{path}" if base else ""


def digest_email(session, cfg, week):
    """Subject, plain text and HTML for the week's digest e-mail."""
    digest = session.scalar(select(Digest).where(Digest.week == week))
    if digest is None:
        raise ValueError(f"No digest for {week}: run `knowledge-rag digest --week {week}` first")
    subject = f"Radar — {week_title(week)}"
    text_lines, html_items = [subject, ""], []
    for number, slug in enumerate(digest.event_slugs, 1):
        event = session.scalar(select(Event).where(Event.slug == slug))
        if event is None:
            continue
        one_liner = (event.explanation or {}).get("one_liner", "")
        link = public_link(cfg, f"events/{slug}/EVENT.md")
        text_lines += [f"{number}. {event.title}", f"   {one_liner}"] + (
            [f"   {link}"] if link else []
        )
        title = (
            f'<a href="{escape(link)}">{escape(event.title)}</a>' if link else escape(event.title)
        )
        html_items.append(f"<li><b>{title}</b><br>{escape(one_liner)}</li>")
    digest_link = public_link(cfg, f"digests/{week}.md")
    footer = (
        f"Digest completo: {digest_link}"
        if digest_link
        else f"Digest completo: radar/digests/{week}.md"
    )
    text_lines += ["", footer]
    html = (
        f"<h2>{escape(subject)}</h2><ol>{''.join(html_items) or '<li>Nessuna novità</li>'}</ol>"
        + (f'<p><a href="{escape(digest_link)}">Digest completo</a></p>' if digest_link else "")
        + "<p style='color:#666'>Per i dettagli apri il file EVENT.md dell'evento, oppure chiedi "
        "a Claude Code di leggerlo e spiegarti come provarlo.</p>"
    )
    return subject, "\n".join(text_lines), html


def build_message(cfg, recipients, subject, text, html, attachments=()):
    """The MIME message: text and HTML alternatives, then (filename, bytes, mime) attachments."""
    message = EmailMessage()
    message["Subject"], message["From"] = subject, cfg.mail_from or cfg.smtp_user
    message["To"] = ", ".join(recipients)
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    for filename, data, mime in attachments:
        maintype, _, subtype = mime.partition("/")
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    return message


def smtp_send(cfg, recipients, subject, text, html, attachments=()):
    message = build_message(cfg, recipients, subject, text, html, attachments)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30) as server:
        if cfg.smtp_starttls:
            server.starttls()
        if cfg.smtp_user:
            server.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
        server.send_message(message)


def send_digest(factory, cfg, week, force=False, sender=smtp_send, config=None):
    """E-mail the digest once per recipient and week (`force` sends it again).

    `config` is config.yaml: with `report.email_pdf: true` the e-mail is the short
    introduction of `report_email` with the PDF report attached. Without it (or with
    `config=None`) the plain digest e-mail is sent, as before. The new e-mail never stops
    the sending:
    - invalid `report` settings or any error building the new e-mail: the plain digest
      e-mail is sent instead;
    - PDF not rendered: the new e-mail goes out without the attachment;
    - the server refuses the message with the attachment as too large (SMTP 552, or 554
      mentioning the size; `_too_large`): one retry without it. Any other failure of the
      sending with the attachment (timeout, dropped connection, ...) is not retried, since
      the message may already have been delivered: the recipients are marked "error" with
      that first error and it is raised, as for the plain sending.
    The error is logged, kept in the recipients' Notification.last_error (state "sent") and
    returned as `pdf_error`. Only a failure of the plain sending marks them "error".
    """
    recipients = [r.strip() for r in cfg.mail_to.split(",") if r.strip()]
    if not cfg.smtp_host or not recipients:
        raise ValueError("Configure SMTP_HOST and MAIL_TO in .env to send the digest")
    mail, pdf_error = None, None
    if config is not None:
        try:
            if _email_pdf(config):
                from knowledge_rag.report_email import compose  # report imports this module

                with factory() as session:
                    mail = compose(session, cfg, config, week)
                pdf_error = mail["pdf_error"]
        except Exception as exc:  # the new e-mail must never block the digest
            mail, pdf_error = None, f"email con PDF non generata: {_error(exc)}"
        if pdf_error:
            log.warning("Report PDF of %s not attached: %s", week, pdf_error)
    if mail is None:
        with factory() as session:
            subject, text, html = digest_email(session, cfg, week)
        attachments = []
    else:
        subject, text, html = mail["subject"], mail["text"], mail["html"]
        attachments = mail["attachments"]
    pending = []
    with factory.begin() as session:
        for recipient in recipients:
            note = session.scalar(
                select(Notification).where(
                    Notification.week == week,
                    Notification.channel == "email",
                    Notification.recipient == recipient,
                )
            )
            if note is None:
                note = Notification(week=week, channel="email", recipient=recipient)
                session.add(note)
            if note.state != "sent" or force:
                pending.append(recipient)
    if not pending:
        return {"sent": 0, "skipped": len(recipients)}
    try:
        if attachments:
            try:
                sender(cfg, pending, subject, text, html, attachments=attachments)
            except Exception as exc:
                if not _too_large(exc):
                    raise
                pdf_error = f"invio con allegato fallito, inviata senza PDF: {_error(exc)}"
                log.warning("Digest %s with PDF not sent, retrying without: %s", week, exc)
                sender(cfg, pending, subject, mail["text_without_pdf"], mail["html_without_pdf"])
        else:
            sender(cfg, pending, subject, text, html)
    except Exception as exc:
        with factory.begin() as session:
            for note in session.scalars(
                select(Notification).where(
                    Notification.week == week, Notification.recipient.in_(pending)
                )
            ):
                note.state, note.last_error = "error", _error(exc)
        raise
    with factory.begin() as session:
        for note in session.scalars(
            select(Notification).where(
                Notification.week == week, Notification.recipient.in_(pending)
            )
        ):
            note.state, note.sent_at = "sent", now()
            note.last_error = f"PDF non allegato: {pdf_error}" if pdf_error else None
    result = {"sent": len(pending), "skipped": len(recipients) - len(pending)}
    if pdf_error:
        result["pdf_error"] = pdf_error
    return result


def _too_large(exc):
    """Whether the SMTP server refused the message for its size (only then a retry is safe)."""
    if not isinstance(exc, smtplib.SMTPResponseException):
        return False
    if exc.smtp_code == 552:
        return True
    message = exc.smtp_error
    if isinstance(message, bytes):
        message = message.decode("utf-8", "replace")
    message = str(message).casefold()
    return exc.smtp_code == 554 and any(w in message for w in ("size", "dimension", "too large"))


def _error(exc):
    return f"{type(exc).__name__}: {str(exc)[:300]}"


def _email_pdf(config):
    from knowledge_rag.report_email import report_settings

    return report_settings(config)["email_pdf"]
