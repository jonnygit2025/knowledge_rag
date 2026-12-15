"""Weekly PDF report: data from the database, semantic HTML, PDF with WeasyPrint.

Only data already in the database is used (events, explanations, digest order, items): no
paid calls. Every significant element of the HTML carries a `data-ui-key` (stable, tied to
its position in the model, never to its text) and a `data-ui-label` (short Italian
description), so a later design step or a review tool can point at "evento-2.novita".

Source categories (`source_category`), first matching rule wins:

1. video: YouTube items (item kind "video", or a youtube.com / youtu.be URL);
2. newsletter: newsletter stories (item kind "newsletter_story", or any kind mentioning
   "newsletter" or "email"), feeds in TLDR format, feeds hosted on a known newsletter domain
   (tldr.tech, alphasignal.ai);
3. paper: the Hugging Face Daily Papers feed (papers.takara.ai) and links to arxiv.org or
   huggingface.co/papers;
4. ufficiale: GitHub releases (releases feed or release page), feeds hosted on an official
   blog domain (OFFICIAL_SITES: OpenAI, Google, DeepMind, AWS ML, Hugging Face blog, Mistral,
   Anthropic, Meta AI) and primary sources fetched for an event from GitHub or one of those
   domains;
5. altro: everything else (e.g. Medium, articles from unknown sites).

For feed items the feed URL decides (a newsletter linking to openai.com stays a newsletter);
items without a feed and primary sources are judged by their own URL. Hosts, not display
names, are matched: names can be renamed in config.yaml, URLs identify the feed.

An event's source list is complete (all weeks, then primary sources): the explanation's
citations are numbered on it. The cover numbers and the event's category labels count only
the news of the report's week; sources of other weeks are marked in the list. Primary
sources (READMEs, original articles fetched for the event; `week=None`, attached to the
event, not to a week) are never counted: not in the cover numbers, not in the event's
category labels, so an event whose only official source is a primary one is not counted as
"con almeno una fonte ufficiale". In the source list they still show their own category
(a GitHub README is labelled "ufficiale"). Explanation
sections are shown only while they match the current sources (`explanation_matches_sources`:
the model saved with the explanation is used, so changing LLM_MODEL does not hide them).
"""

import re
from datetime import timedelta
from html import escape, unescape
from importlib import resources
from urllib.parse import urlsplit

from sqlalchemy import select

from knowledge_rag.events import ROME, SECTIONS, parse_week, week_title
from knowledge_rag.models import Digest, Event, EventItem, Feed, Item
from knowledge_rag.radar import aware
from knowledge_rag.weekly import (
    candidates,
    digest_settings,
    event_sources,
    explanation_matches_sources,
    is_release,
)

CATEGORIES = {
    "ufficiale": "Fonte ufficiale",
    "newsletter": "Newsletter",
    "video": "Video",
    "paper": "Paper",
    "altro": "Altro",
}
# (host, path prefix): official blogs and release pages. Subdomains of a host match too.
OFFICIAL_SITES = (
    ("openai.com", ""),
    ("deepmind.google", ""),
    ("research.google", ""),
    ("blog.google", ""),
    ("ai.google.dev", ""),
    ("aws.amazon.com", "/blogs/machine-learning"),
    ("huggingface.co", "/blog"),
    ("mistral.ai", ""),
    ("anthropic.com", ""),
    ("ai.meta.com", ""),
)
NEWSLETTER_HOSTS = ("tldr.tech", "alphasignal.ai")
VIDEO_HOSTS = ("youtube.com", "youtu.be")
PAPER_SITES = (("papers.takara.ai", ""), ("arxiv.org", ""), ("huggingface.co", "/papers"))
# Section keys of the explanation (events.SECTIONS) -> stable ui-key names.
SECTION_KEYS = {
    "what": "cosa-e",
    "new": "novita",
    "how_to_start": "come-iniziare",
    "why": "perche",
    "caveats": "avvertenze",
}
WEEKDAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
MONTHS = (
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre"
).split()
BRIEF_EVENTS = 3


# ---------------------------------------------------------------------------- categories
def _host_path(url):
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return "", ""
    return (parts.hostname or "").casefold(), parts.path or "/"


def _on(url, sites):
    host, path = _host_path(url)
    for site_host, prefix in sites:
        if (host == site_host or host.endswith("." + site_host)) and path.startswith(prefix):
            return True
    return False


def source_category(source):
    """Category of a source dict (see the module docstring for the rules).

    The category of a primary source (`kind="primary"`) is shown on its row of the source
    list only: `report_data` leaves primary sources out of the week's counts and of the
    event's categories.
    """
    kind = (source.get("kind") or "").casefold()
    url, feed_url = source.get("url") or "", source.get("feed_url") or ""
    own = feed_url or url  # a feed item is judged by its feed, anything else by its URL
    if kind == "video" or _on(url, [(h, "") for h in VIDEO_HOSTS]):
        return "video"
    if (
        "newsletter" in kind
        or "email" in kind
        or (source.get("feed_kind") or "") == "tldr"
        or _on(own, [(h, "") for h in NEWSLETTER_HOSTS])
    ):
        return "newsletter"
    if _on(own, PAPER_SITES):
        return "paper"
    if kind != "primary" and is_release(Item(url=url), feed_url):
        return "ufficiale"
    if _on(own, OFFICIAL_SITES):
        return "ufficiale"
    if kind == "primary" and _on(url, [("github.com", "")]):
        return "ufficiale"
    return "altro"


# --------------------------------------------------------------------------------- data
def _day_label(day):
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def _date_label(value):
    if not value:
        return ""
    day = aware(value).astimezone(ROME).date()
    return f"{day.day:02d}/{day.month:02d}/{day.year}"


def _source_key(source):
    url = re.split(r"[?#]", source.get("url") or "", maxsplit=1)[0].rstrip("/").casefold()
    return url or (source.get("title") or "").strip().casefold()


def _brief(events, others, stats):
    if not events and not others:
        return "Nessuna novità rilevante questa settimana."
    parts = [
        f"Questa settimana il radar ha raccolto {stats['events']} "
        + ("evento" if stats["events"] == 1 else "eventi")
        + f" da {stats['sources']} "
        + ("fonte" if stats["sources"] == 1 else "fonti")
        + (
            f", {stats['official_events']} con almeno una fonte ufficiale."
            if stats["official_events"]
            else "."
        )
    ]
    if events:
        lead = []
        for event in events[:BRIEF_EVENTS]:
            one_liner = event["one_liner"].rstrip(". ")
            lead.append(f"{event['title']}" + (f": {one_liner}" if one_liner else ""))
        parts.append("In primo piano: " + "; ".join(lead) + ".")
    if others:
        parts.append(
            f"In fondo trovi {len(others)} "
            + ("altra notizia" if len(others) == 1 else "altre notizie")
            + " non raggruppate in eventi."
        )
    return " ".join(parts)


def report_data(session, cfg, config, week):
    """Everything the weekly report shows, read from the database (no paid calls).

    Each event lists all its sources with their category, primary sources included. The
    cover `stats` and the event's `categories` use only the sources of the report's week
    (`in_week`): sources of other weeks and primary sources (`week=None`) are not counted.
    """
    settings = digest_settings(config)
    digest = session.scalar(select(Digest).where(Digest.week == week))
    if digest is None:
        raise ValueError(f"No digest for {week}: run `knowledge-rag digest --week {week}` first")
    current_model = settings["model"] or cfg.llm_model
    monday = parse_week(week)
    days = [monday + timedelta(days=n) for n in range(7)]
    events = []
    for slug in digest.event_slugs:
        event = session.scalar(select(Event).where(Event.slug == slug))
        if event is None:
            continue
        number = len(events) + 1
        explanation = event.explanation or {}
        found = event_sources(session, event)
        # Old explanations (error, or sources changed since) may cite the wrong numbers:
        # their sections are left out, only the one-liner stays. The model that wrote the
        # explanation counts, not today's LLM_MODEL; rows without it try the digests' model.
        last_digest = session.scalar(select(Digest).where(Digest.week == event.last_week))
        current = explanation_matches_sources(
            event,
            found,
            (last_digest.model if last_digest else None, digest.model, current_model),
        )
        sources = []
        for index, source in enumerate(found, 1):
            item_week = source.get("week")
            sources.append(
                {
                    "number": index,
                    "title": source["title"] or "",
                    "source": source["source"] or "",
                    "url": source.get("url") or "",
                    "date": _date_label(source.get("date")),
                    "category": source_category(source),
                    # The full list keeps the citation numbers; counts and categories use
                    # only the news of the report's week.
                    "in_week": item_week == week,
                    "other_week": (
                        ""
                        if not item_week or item_week == week
                        else ("precedente" if item_week < week else "successiva")
                    ),
                }
            )
        in_week = [s for s in sources if s["in_week"]]
        # Timeline date: the oldest item of the event inside this week.
        dates = [
            aware(item.published_at or item.first_seen_at)
            for item in session.scalars(
                select(Item)
                .join(EventItem, EventItem.item_id == Item.id)
                .where(EventItem.event_id == event.id, EventItem.week == week)
            )
        ]
        start = min(dates).astimezone(ROME).date() if dates else monday
        start = min(max(start, days[0]), days[-1])
        week_sources = sorted(
            {
                item.source_name
                for item in session.scalars(
                    select(Item)
                    .join(EventItem, EventItem.item_id == Item.id)
                    .where(EventItem.event_id == event.id, EventItem.week == week)
                )
                if item.source_name
            }
        )
        events.append(
            {
                "number": number,
                "slug": event.slug,
                "title": event.title,
                "one_liner": explanation.get("one_liner") or "",
                "explained": current and bool(explanation.get("what")),
                "sections": [
                    {"key": key, "ui": SECTION_KEYS[key], "heading": heading, "text": text}
                    for key, heading in SECTIONS
                    if current and (text := (explanation.get(key) or "").strip())
                ],
                "sources": sources,
                "categories": [c for c in CATEGORIES if any(s["category"] == c for s in in_week)],
                "start": start,
                "week_sources": week_sources,
            }
        )
    grouped = set(session.scalars(select(EventItem.item_id).where(EventItem.week == week)))
    others = []
    for item, enrichment in candidates(session, week, settings):
        if item.id in grouped:
            continue
        feed = session.get(Feed, item.feed_id) if item.feed_id else None
        source = {
            "kind": item.kind,
            "url": item.url,
            "feed_url": feed.url if feed else "",
            "feed_kind": feed.kind if feed else "",
        }
        others.append(
            {
                "title": item.title,
                "url": item.url or "",
                "source": item.source_name or "",
                "summary": enrichment.summary or "",
                "category": source_category(source),
            }
        )
    others = others[: settings["max_others"]]
    distinct = {_source_key(s) for e in events for s in e["sources"] if s["in_week"]}
    distinct |= {_source_key(o) for o in others}
    distinct.discard("")
    stats = {
        "events": len(events),
        "sources": len(distinct),
        "official_events": sum("ufficiale" in e["categories"] for e in events),
    }
    timeline = [
        {
            "date": day,
            "label": _day_label(day),
            "events": [
                {"number": e["number"], "title": e["title"], "sources": e["week_sources"]}
                for e in events
                if e["start"] == day
            ],
        }
        for day in days
    ]
    return {
        "week": week,
        "title": f"Radar — {week_title(week)}",
        "week_title": week_title(week),
        "stats": stats,
        "brief": _brief(events, others, stats),
        "timeline": timeline,
        "events": events,
        "others": others,
    }


# --------------------------------------------------------------------------------- HTML
def safe_url(url):
    """The URL when it is an absolute http(s) link, otherwise an empty string."""
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return url if parts.scheme in ("http", "https") and parts.netloc else ""


def _attrs(key, label, extra=""):
    return f' data-ui-key="{escape(key)}" data-ui-label="{escape(label)}"{extra}'


# Inline code, then Markdown links: the URL admits one level of balanced parentheses.
INLINE_TOKEN = re.compile(
    r"`(?P<code>[^`\n]+)`"
    r"|\[(?P<label>[^\]\[\n]+)\]\((?P<url>(?:[^()\s]|\([^()\s]*\))+)\)"
)


def _text(text, cite=None):
    """Escape plain text, then **bold** and (when cite is given) citations [n]."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(text))
    if cite:
        text = re.sub(r"( ?)((?:\[\d+\])+)", lambda m: _cite_group(m, cite), text)
    return text


def _inline(text, cite):
    """Escape, then simple Markdown: `code`, **bold**, [text](url) and citations [n].

    Code spans and links are swapped for placeholders first, so citations are applied only
    to plain text (never inside an href or a code span), then put back. A "link" whose label
    is only digits is left as text: "[2](v1.2)" is citation [2] and the text "(v1.2)".
    """
    tokens = []

    def hold(match):
        if match.group("code") is not None:
            html = f"<code>{escape(match.group('code'))}</code>"
        elif re.fullmatch(r"\d+", match.group("label").strip()):
            # "[2](v1.2)" is citation 2 followed by text, not a link labelled "2".
            return match.group(0)
        else:
            label = _text(match.group("label"))
            url = safe_url(unescape(match.group("url")))
            html = f'<a href="{escape(url)}">{label}</a>' if url else label
        tokens.append(html)
        return f"\x00{len(tokens) - 1}\x00"

    text = INLINE_TOKEN.sub(hold, text.replace("\x00", ""))
    return re.sub(r"\x00(\d+)\x00", lambda m: tokens[int(m.group(1))], _text(text, cite))


def _cite_group(match, cite):
    """A run of citations [n][m] with the space before it, kept on one line with the word.

    The space goes inside a no-wrap span: the citation never starts a line, and WeasyPrint
    avoids a line-breaking bug with inline links at the end of a full line (it would break
    the line at its first word).
    """
    links = re.sub(r"\[(\d+)\]", cite, match.group(2))
    return f'<span class="cit-gruppo">{match.group(1)}{links}</span>'


def _rich(text, cite):
    """Paragraphs, bullet/numbered lists and fenced code blocks of simple Markdown.

    A block fenced by ``` (with or without a language) is printed as it is, escaped, in
    <pre><code>: no joined lines, headings, lists or citations inside it. A block left
    open runs to the end of the text.
    """
    blocks, para, items, ordered = [], [], [], False
    code = None  # lines of the open fenced block

    def flush_code():
        nonlocal code
        blocks.append(f"<pre><code>{escape(chr(10).join(code))}</code></pre>")
        code = None

    def flush():
        nonlocal para, items
        if para:
            blocks.append(f"<p>{_inline(' '.join(para), cite)}</p>")
        if items:
            tag = "ol" if ordered else "ul"
            lis = "".join(f"<li>{_inline(item, cite)}</li>" for item in items)
            blocks.append(f"<{tag}>{lis}</{tag}>")
        para, items = [], []

    for line in text.splitlines():
        stripped = line.strip()
        if code is not None:
            if stripped.startswith("```"):
                flush_code()
            else:
                code.append(line)
            continue
        if stripped.startswith("```"):
            flush()
            code = []
            continue
        bullet = re.match(r"^[-*]\s+(.*)", stripped)
        number = re.match(r"^\d+[.)]\s+(.*)", stripped)
        if not stripped:
            flush()
        elif bullet or number:
            if para or (items and ordered != bool(number)):
                flush()
            ordered = bool(number)
            items.append((bullet or number).group(1))
        elif items:
            items[-1] += " " + stripped  # continuation of the list item
        else:
            para.append(stripped.lstrip("#").strip())
    flush()
    if code is not None:
        flush_code()
    return "".join(blocks)


def _citation(event_number, count):
    def cite(match):
        number = int(match.group(1))
        if 1 <= number <= count:
            return f'<a class="cit" href="#evento-{event_number}-fonte-{number}">[{number}]</a>'
        return match.group(0)

    return cite


def _link(title, url):
    url = safe_url(url)
    return f'<a href="{escape(url)}">{escape(title)}</a>' if url else escape(title)


def _stylesheet():
    return (
        resources.files("knowledge_rag")
        .joinpath("report_assets", "report.css")
        .read_text(encoding="utf-8")
    )


CATEGORY_SHORT = {
    "ufficiale": "Ufficiale",
    "newsletter": "Newsletter",
    "video": "Video",
    "paper": "Paper",
    "altro": "Altro",
}


def _chip(category, short=False):
    text = (CATEGORY_SHORT if short else CATEGORIES)[category]
    return f'<span class="categoria categoria-{category}">{escape(text)}</span>'


def _cover(data):
    stats = data["stats"]
    numbers = (
        ("eventi", stats["events"], "eventi", "Numero di eventi"),
        ("fonti", stats["sources"], "fonti citate", "Numero di fonti distinte"),
        (
            "ufficiali",
            stats["official_events"],
            "con fonte ufficiale",
            "Eventi con fonte ufficiale",
        ),
    )
    cells = "".join(
        f"<td{_attrs(f'copertina.numeri.{key}', label)}>"
        f'<span class="numero">{value}</span><span class="etichetta">{escape(text)}</span></td>'
        for key, value, text, label in numbers
    )
    # Contents: one line per event, plus the other news, with page numbers (CSS).
    entries = []
    for event in data["events"]:
        n = event["number"]
        entries.append(
            f"<li{_attrs(f'copertina.sommario.evento-{n}', f'Evento {n} nel sommario')}>"
            f'<a href="#evento-{n}"><span class="n">{n:02d}</span>'
            f'<span class="voce">{escape(event["title"])}</span></a></li>'
        )
    if data["others"]:
        entries.append(
            f"<li{_attrs('copertina.sommario.altre', 'Altre notizie nel sommario')}>"
            f'<a href="#altre"><span class="n">+</span>'
            f'<span class="voce">Altre notizie ({len(data["others"])})</span></a></li>'
        )
    contents = (
        f'<nav class="sommario"{_attrs("copertina.sommario", "Sommario")}>'
        f"<h2>In questo numero</h2><ol>{''.join(entries)}</ol></nav>"
        if entries
        else ""
    )
    return (
        f'<section class="copertina"{_attrs("copertina", "Copertina")}>'
        f'<p class="testata"{_attrs("copertina.testata", "Testata del report")}>Radar AI</p>'
        '<div class="sottotestata">'
        f"<h1{_attrs('copertina.titolo', 'Titolo del report')}>Report settimanale</h1>"
        f'<p class="settimana"{_attrs("copertina.settimana", "Settimana del report")}>'
        f"{escape(data['week_title'].capitalize())}</p></div>"
        f'<table class="numeri"{_attrs("copertina.numeri", "Numeri della settimana")}>'
        f"<tr>{cells}</tr></table>{contents}</section>"
    )


def _brief_html(data):
    return (
        f'<section class="breve"{_attrs("breve", "La settimana in breve")}>'
        f"<h2{_attrs('breve.titolo', 'Titolo della sezione in breve')}>La settimana in breve</h2>"
        f"<p{_attrs('breve.testo', 'Testo della settimana in breve')}>{escape(data['brief'])}</p>"
        "</section>"
    )


def _timeline_html(data):
    categories = {e["number"]: e["categories"] for e in data["events"]}
    days = []
    for d, day in enumerate(data["timeline"], 1):
        key = f"timeline.giorno-{d}"
        rows = []
        for n, event in enumerate(day["events"], 1):
            sources = ", ".join(event["sources"])
            chips = "".join(_chip(c, short=True) for c in categories.get(event["number"], []))
            rows.append(
                f"<li{_attrs(f'{key}.evento-{n}', f'Evento {n} del giorno {d} nella timeline')}>"
                f'<a class="titolo-tl" href="#evento-{event["number"]}">{escape(event["title"])}</a>'
                f'<a class="pagina" href="#evento-{event["number"]}"></a>'
                + (
                    f'<span class="riga-tl">{chips}'
                    + (f'<span class="fonti-brevi">{escape(sources)}</span>' if sources else "")
                    + "</span>"
                    if chips or sources
                    else ""
                )
                + "</li>"
            )
        body = (
            f'<ul class="eventi-giorno">{"".join(rows)}</ul>'
            if rows
            else f'<p class="vuoto"{_attrs(f"{key}.vuoto", f"Giorno {d} senza eventi")}>'
            "Nessun nuovo evento</p>"
        )
        weekday, _, date = day["label"].partition(" ")
        days.append(
            f'<tr class="giorno{"" if rows else " giorno-vuoto"}"{_attrs(key, f"Giorno {d} della timeline")}>'
            f"<th{_attrs(f'{key}.data', f'Data del giorno {d}')}>"
            f'<span class="giorno-settimana">{escape(weekday)}</span> '
            f'<span class="giorno-data">{escape(date)}</span></th>'
            f"<td>{body}</td></tr>"
        )
    legend = "".join(_chip(c, short=True) for c in CATEGORIES)
    return (
        f'<section class="timeline"{_attrs("timeline", "Timeline della settimana")}>'
        f"<h2{_attrs('timeline.titolo', 'Titolo della timeline')}>Giorno per giorno</h2>"
        f'<p class="legenda"{_attrs("timeline.legenda", "Legenda dei tipi di fonte")}>'
        f'<span class="legenda-titolo">Tipi di fonte</span>{legend}</p>'
        f'<table class="giorni">{"".join(days)}</table></section>'
    )


def _other_week_label(n, s, source):
    return f"Fonte {s} dell'evento {n}: settimana {source['other_week']}"


def _event_html(event):
    n = event["number"]
    key = f"evento-{n}"
    cite = _citation(n, len(event["sources"]))
    parts = [
        f'<section class="evento" id="{key}"{_attrs(key, f"Evento {n}")}>',
        f'<p class="numero-evento"{_attrs(f"{key}.numero", f"Numero dell'evento {n}")}>'
        f"Evento {n}</p>",
        f"<h2{_attrs(f'{key}.titolo', f"Titolo dell'evento {n}")}>{escape(event['title'])}</h2>",
    ]
    if event["categories"]:
        tags = "".join(_chip(c) for c in event["categories"])
        parts.append(
            f'<p class="categorie"{_attrs(f"{key}.categorie", f"Tipi di fonte dell'evento {n}")}>'
            f"{tags}</p>"
        )
    if event["one_liner"]:
        parts.append(
            f'<p class="sintesi"{_attrs(f"{key}.sintesi", f"Sintesi dell'evento {n}")}>'
            f"{escape(event['one_liner'])}</p>"
        )
    if not event["explained"]:
        parts.append(
            f'<p class="nota"{_attrs(f"{key}.nota", f"Nota sulla spiegazione dell'evento {n}")}>'
            "Spiegazione non ancora aggiornata: restano le fonti.</p>"
        )
    body = []
    for section in event["sections"]:
        skey = f"{key}.{section['ui']}"
        label = f"{section['heading']} (evento {n})"
        body.append(
            f'<div class="sezione sezione-{section["ui"]}"{_attrs(skey, label)}>'
            f"<h3>{escape(section['heading'])}</h3>"
            # The explanation text sits on a light note background; the heading stays as is.
            f'<div class="testo">{_rich(section["text"], cite)}</div></div>'
        )
    if body:
        parts.append(f'<div class="corpo">{"".join(body)}</div>')  # two columns (CSS)
    if event["sources"]:
        rows = []
        for source in event["sources"]:
            s = source["number"]
            meta = " · ".join(x for x in (source["source"], source["date"]) if x)
            url = safe_url(source["url"])
            other = (
                f'<span class="altra-settimana"'
                f"{_attrs(f'{key}.fonti.fonte-{s}.settimana', _other_week_label(n, s, source))}>"
                f"settimana {source['other_week']}</span>"
                if source["other_week"]
                else ""
            )
            rows.append(
                f'<li id="{key}-fonte-{s}" class="fonte categoria-{source["category"]}"'
                f"{_attrs(f'{key}.fonti.fonte-{s}', f"Fonte {s} dell'evento {n}")}>"
                f'<span class="num">{s}</span>'
                f'<span class="titolo-fonte">{_link(source["title"], url)}</span>'
                f'<span class="meta">{_chip(source["category"], short=True)}'
                f"{escape(meta)}{other}</span>"
                + (f'<span class="url">{escape(url)}</span>' if url else "")
                + "</li>"
            )
        parts.append(
            f'<div class="fonti"{_attrs(f"{key}.fonti", f"Fonti dell'evento {n}")}>'
            f'<h3>Fonti</h3><ol class="elenco-fonti">{"".join(rows)}</ol></div>'
        )
    parts.append("</section>")
    return "".join(parts)


def _others_html(data):
    if not data["others"]:
        return ""
    rows = []
    for n, item in enumerate(data["others"], 1):
        rows.append(
            f'<li class="notizia categoria-{item["category"]}"'
            f"{_attrs(f'altre.notizia-{n}', f'Altra notizia {n}')}>"
            f'<span class="titolo-notizia">{_link(item["title"], item["url"])}</span>'
            f'<span class="meta">{_chip(item["category"], short=True)}'
            f"{escape(item['source'])}</span>"
            + (
                f'<span class="riassunto">{escape(item["summary"])}</span>'
                if item["summary"]
                else ""
            )
            + "</li>"
        )
    return (
        f'<section class="altre" id="altre"{_attrs("altre", "Altre notizie")}>'
        f"<h2{_attrs('altre.titolo', 'Titolo delle altre notizie')}>Altre notizie</h2>"
        f'<ul class="elenco-notizie">{"".join(rows)}</ul></section>'
    )


def render_report_html(data):
    """Complete HTML document (A4, Italian) of the weekly report, CSS embedded."""
    events = "".join(_event_html(e) for e in data["events"])
    if not events:
        events = (
            f'<section class="eventi-vuoti"{_attrs("eventi.vuoto", "Nessun evento")}>'
            "<p>Nessun evento questa settimana.</p></section>"
        )
    footer = (
        f'<footer class="piede"{_attrs("piede", "Piede del report")}>'
        "<p>Generato dal Knowledge RAG con i dati del radar. Le spiegazioni riassumono ciò che "
        "dicono le fonti: verifica comandi, versioni e dettagli nelle fonti originali.</p>"
        "</footer>"
    )
    return (
        '<!DOCTYPE html>\n<html lang="it">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(data['title'])}</title>\n"
        f"<style>\n{_stylesheet()}</style>\n</head>\n<body>\n"
        f"{_cover(data)}\n"
        f'<div class="pagina-breve">{_brief_html(data)}\n{_timeline_html(data)}</div>\n'
        f"{events}\n{_others_html(data)}\n{footer}\n</body>\n</html>\n"
    )


def render_pdf(html):
    """PDF bytes of the report (WeasyPrint is imported here: the module works without it)."""
    return render_pdf_pages(html)[0]


def render_pdf_pages(html):
    """PDF bytes and page count (the page tree is compressed: it cannot be read back)."""
    from weasyprint import HTML

    document = HTML(string=html).render()
    return document.write_pdf(), len(document.pages)
