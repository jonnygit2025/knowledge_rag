"""Pure parsers for feeds, newsletter issues and library notes (standard library only)."""

import re
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = re.compile(r"^(utm_[a-z]+|ref|ref_src|source|mc_cid|mc_eid|fbclid|gclid)$")
ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
MAX_FEED_BYTES = 3_000_000


def clean_url(url):
    """Remove tracking parameters only; keep parameters that may identify content."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    kept = [(k, v) for k, v in query if not TRACKING_PARAMS.match(k.casefold())]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), ""))


class _TextExtractor(HTMLParser):
    BLOCK = {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def strip_html(value):
    if not value:
        return ""
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = "".join(parser.parts)
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _date(value):
    if not value:
        return None
    value = value.strip()
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _text(element, path):
    found = element.find(path)
    return (found.text or "").strip() if found is not None and found.text else ""


def parse_feed(data):
    """Parse RSS 2.0 or Atom bytes into entries. Entity declarations are refused."""
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("Feed exceeds size limit")
    if b"<!ENTITY" in data[:4096].upper():
        raise ValueError("Feeds declaring XML entities are not accepted")
    root = ET.fromstring(data)
    entries = []
    if root.tag == "rss" or root.find("channel") is not None:
        for item in root.iter("item"):
            link = _text(item, "link")
            guid = _text(item, "guid") or link
            entries.append(
                {
                    "guid": guid,
                    "title": unescape(_text(item, "title")),
                    "link": link,
                    "published_at": _date(_text(item, "pubDate")),
                    "summary": _text(item, "description"),
                    "content": _text(item, CONTENT),
                    "categories": [c.text.strip() for c in item.findall("category") if c.text],
                }
            )
    elif root.tag == f"{ATOM}feed":
        for item in root.iter(f"{ATOM}entry"):
            link = ""
            for candidate in item.findall(f"{ATOM}link"):
                if candidate.get("rel", "alternate") == "alternate":
                    link = candidate.get("href", "")
                    break
            entries.append(
                {
                    "guid": _text(item, f"{ATOM}id") or link,
                    "title": unescape(_text(item, f"{ATOM}title")),
                    "link": link,
                    "published_at": _date(
                        _text(item, f"{ATOM}published") or _text(item, f"{ATOM}updated")
                    ),
                    "summary": _text(item, f"{ATOM}summary"),
                    "content": _text(item, f"{ATOM}content"),
                    "categories": [
                        c.get("term", "") for c in item.findall(f"{ATOM}category") if c.get("term")
                    ],
                }
            )
    else:
        raise ValueError("Unsupported feed format (expected RSS 2.0 or Atom)")
    return [entry for entry in entries if entry["guid"] and entry["title"]]


READ_TIME = re.compile(r"\s*\((\d+)\s+minute\s+read\)\s*$", re.I)
NON_ARTICLE = re.compile(r"\((sponsor|\d+\s+minute\s+(form|survey))\)", re.I)
SELF_PROMO = re.compile(r"^https?://([a-z0-9-]+\.)*tldr\.tech(/|$)", re.I)


class _IssueParser(HTMLParser):
    """Collect <h3> headings with their first link and following text (TLDR-style issues)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.current, self.in_h3, self.skip = [], None, False, 0
        self.open_href = ""  # href of the <a> currently open, for <a><h3>…</h3></a> layouts

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "h3":
            self.in_h3 = True
            # TLDR wraps the heading in the link (<a href><h3>); older layouts nest it inside.
            self.current = {"title": "", "url": self.open_href, "body": []}
            self.blocks.append(self.current)
        elif tag == "a":
            self.open_href = dict(attrs).get("href") or ""
            if self.in_h3 and self.current is not None and not self.current["url"]:
                self.current["url"] = self.open_href
        elif tag in ("p", "br", "div", "li") and self.current is not None:
            self.current["body"].append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        elif tag == "h3":
            self.in_h3 = False
        elif tag == "a":
            self.open_href = ""

    def handle_data(self, data):
        if self.skip or self.current is None:
            return
        if self.in_h3:
            self.current["title"] += data
        else:
            self.current["body"].append(data)


def split_issue(html, max_summary_chars=1500):
    """Split a newsletter issue page into stories; sponsors and forms are excluded."""
    parser = _IssueParser()
    parser.feed(html)
    parser.close()
    stories, section = [], ""
    for block in parser.blocks:
        title = re.sub(r"\s+", " ", block["title"]).strip()
        body = re.sub(r"[ \t ]+", " ", "".join(block["body"]))
        body = "\n".join(line.strip() for line in body.splitlines() if line.strip())
        if not title:
            continue
        if not block["url"]:
            section = title  # Section headings ("Headlines & Launches") have no link.
            continue
        if NON_ARTICLE.search(title):
            continue
        if SELF_PROMO.match(block["url"]):
            continue  # links back to the newsletter itself (community, referral, jobs)
        minutes = READ_TIME.search(title)
        stories.append(
            {
                "title": READ_TIME.sub("", title).strip(),
                "url": clean_url(block["url"]),
                "summary": body[:max_summary_chars],
                "section": section,
                "read_minutes": int(minutes.group(1)) if minutes else None,
            }
        )
    return stories


LIB_DATE = re.compile(r"^\s*data\s*:?\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*$", re.I)
LIB_LINK = re.compile(r"^\s*link\s*:?\s*(https?://\S+)\s*$", re.I)


def parse_library_note(text, header_lines=12):
    """Read optional 'data GG/MM/AAAA' and 'link : URL' lines at the top of a note."""
    meta = {"published_at": None, "url": "", "title": ""}
    for line in text.splitlines()[:header_lines]:
        if meta["published_at"] is None and (match := LIB_DATE.match(line)):
            day, month, year = map(int, match.groups())
            try:
                meta["published_at"] = datetime(year, month, day, tzinfo=UTC)
            except ValueError:
                pass
        elif not meta["url"] and (match := LIB_LINK.match(line)):
            meta["url"] = clean_url(match.group(1))
    for line in text.splitlines():
        if line.startswith("# "):
            meta["title"] = line[2:].strip()
            break
    return meta


def parse_since(value):
    """Accept '2026-01-01', a date or a datetime; return an aware UTC datetime or None."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    return datetime.fromisoformat(str(value)).replace(tzinfo=UTC)
