"""Weekly PDF report: data from the database, HTML with stable ui-keys, PDF."""

import re
from datetime import UTC, datetime
from html.parser import HTMLParser

import pytest
from sqlalchemy import select
from test_events import FakeLLM, add_item, fake_read, seed

from knowledge_rag.models import Digest, Event, EventItem, Feed, Item
from knowledge_rag.report import (
    _citation,
    _rich,
    render_pdf,
    render_report_html,
    report_data,
    safe_url,
    source_category,
)
from knowledge_rag.weekly import build_week

WEEK = "2026-W49"
EXPLANATION = {
    "one_liner": 'Riga <breve> & "citata"',
    "what": "Cos'è <script>alert(1)</script> & co [1] [2].",
    "new": "- punto **uno** [3]\n- punto `<code>` [9]",
    "how_to_start": "Vedi [repo](https://github.com/qwen/ocr) e [male](javascript:alert(1)).",
    "why": "Perché sì.",
    "caveats": "Da verificare.",
}


TITLE = 'Qwen <OCR> & "amici"'
OPENAI_FEED = "https://openai.com/news/rss.xml"


def official(session, item):
    """Move an item to the OpenAI News feed (an official source)."""
    feed = session.scalar(select(Feed).where(Feed.url == OPENAI_FEED))
    if feed is None:
        feed = Feed(url=OPENAI_FEED, name="OpenAI News")
        session.add(feed)
        session.flush()
    item.feed_id, item.source_name, item.kind = feed.id, "OpenAI News", "article"


def build(factory, cfg):
    seed(factory, cfg)
    with factory.begin() as session:
        official(session, session.scalar(select(Item).where(Item.item_key == "b")))
    llm = FakeLLM([{"slug": "qwen-ocr", "title": TITLE, "items": [1, 2]}])
    build_week(factory, cfg, llm, {}, WEEK, read=fake_read)
    with factory.begin() as session:
        # The explanation's text does not enter its fingerprint: it stays current.
        session.scalar(select(Event).where(Event.slug == "qwen-ocr")).explanation = EXPLANATION


@pytest.fixture()
def data(factory, cfg):
    build(factory, cfg)
    with factory() as session:
        return report_data(session, cfg, {}, WEEK)


class Keys(HTMLParser):
    def __init__(self):
        super().__init__()
        self.keys, self.unlabelled = [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-ui-key" in attrs:
            self.keys.append(attrs["data-ui-key"])
            if not attrs.get("data-ui-label"):
                self.unlabelled.append(attrs["data-ui-key"])


def keys_of(html):
    parser = Keys()
    parser.feed(html)
    return parser


def test_report_data_from_the_database(data):
    assert data["week"] == WEEK
    assert data["title"] == "Radar — settimana 49 (30 novembre – 6 dicembre 2026)"
    # Counts use the week's news only: items a and b plus the ungrouped "Minor tool" (the
    # primary sources are listed, not counted).
    assert data["stats"] == {"events": 1, "sources": 3, "official_events": 1}
    [event] = data["events"]
    assert event["number"] == 1 and event["one_liner"] == EXPLANATION["one_liner"]
    assert [s["ui"] for s in event["sections"]] == [
        "cosa-e",
        "novita",
        "come-iniziare",
        "perche",
        "avvertenze",
    ]
    categories = [s["category"] for s in event["sources"]]
    assert categories[:2] == ["newsletter", "ufficiale"]  # TLDR story, OpenAI News
    assert event["categories"] == ["ufficiale", "newsletter"]
    assert event["explained"] and all(not s["other_week"] for s in event["sources"])
    readme = next(s for s in event["sources"] if s["url"] == "https://github.com/qwen/ocr")
    assert readme["category"] == "ufficiale"
    assert [s["number"] for s in event["sources"]] == list(range(1, len(categories) + 1))
    # Item dates: Wednesday 2 December, third day of the week.
    assert [len(day["events"]) for day in data["timeline"]] == [0, 0, 1, 0, 0, 0, 0]
    assert data["timeline"][2]["label"] == "mercoledì 2 dicembre"
    assert data["timeline"][2]["events"][0]["sources"] == ["OpenAI News", "TLDR AI"]
    assert [o["title"] for o in data["others"]] == ["Minor tool"]
    assert data["others"][0]["category"] == "newsletter"
    assert "Qwen" in data["brief"] and "1 evento da 3 fonti" in data["brief"]


def test_report_html_has_unique_labelled_keys(data):
    html = render_report_html(data)
    parser = keys_of(html)
    assert len(parser.keys) == len(set(parser.keys))
    assert parser.unlabelled == []
    expected = {
        "copertina",
        "copertina.titolo",
        "copertina.settimana",
        "copertina.numeri",
        "copertina.numeri.eventi",
        "copertina.numeri.fonti",
        "copertina.numeri.ufficiali",
        "breve",
        "breve.titolo",
        "breve.testo",
        "timeline",
        "timeline.titolo",
        "timeline.giorno-3.evento-1",
        "evento-1",
        "evento-1.titolo",
        "evento-1.sintesi",
        "evento-1.cosa-e",
        "evento-1.novita",
        "evento-1.come-iniziare",
        "evento-1.perche",
        "evento-1.avvertenze",
        "evento-1.fonti",
        "altre",
        "altre.titolo",
        "altre.notizia-1",
        "piede",
    }
    expected |= {f"timeline.giorno-{d}" for d in range(1, 8)}
    expected |= {f"timeline.giorno-{d}.data" for d in range(1, 8)}
    sources = len(data["events"][0]["sources"])
    expected |= {f"evento-1.fonti.fonte-{n}" for n in range(1, sources + 1)}
    assert expected <= set(parser.keys)
    assert '<html lang="it">' in html and "size: A4" in html  # stylesheet from the package
    assert "<script" not in html.casefold()


def test_report_html_escapes_text_and_links_citations(data):
    html = render_report_html(data)
    assert "Qwen &lt;OCR&gt; &amp; &quot;amici&quot;" in html
    assert "Riga &lt;breve&gt; &amp; &quot;citata&quot;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co" in html
    assert "<code>&lt;code&gt;</code>" in html and "<strong>uno</strong>" in html
    for n in (1, 2, 3):
        assert f'<a class="cit" href="#evento-1-fonte-{n}">[{n}]</a>' in html
        assert f'id="evento-1-fonte-{n}"' in html
    assert "#evento-1-fonte-9" not in html and "[9]" in html  # no source 9: plain text
    assert '<a href="https://github.com/qwen/ocr">repo</a>' in html
    assert "javascript:" not in html and "male" in html
    # Every href is an internal anchor or an http(s) URL.
    assert all(re.match(r"#|https?://", h) for h in re.findall(r'href="([^"]*)"', html))


def test_report_of_an_empty_week(factory, cfg):
    build_week(factory, cfg, FakeLLM([]), {}, WEEK, read=fake_read)
    with factory() as session:
        data = report_data(session, cfg, {}, WEEK)
        with pytest.raises(ValueError, match="No digest"):
            report_data(session, cfg, {}, "2026-W40")
    assert data["stats"] == {"events": 0, "sources": 0, "official_events": 0}
    assert data["brief"] == "Nessuna novità rilevante questa settimana."
    parser = keys_of(render_report_html(data))
    assert len(parser.keys) == len(set(parser.keys)) and "piede" in parser.keys


@pytest.mark.parametrize(
    ("source", "category"),
    [
        ({"kind": "video", "url": "https://www.youtube.com/watch?v=x"}, "video"),
        ({"kind": "primary", "url": "https://youtu.be/x"}, "video"),
        (
            {
                "kind": "newsletter_story",
                "url": "https://openai.com/index/x",
                "feed_url": "https://tldr.tech/api/rss/ai",
                "feed_kind": "tldr",
            },
            "newsletter",
        ),
        (
            {
                "kind": "article",
                "url": "https://alphasignal.ai/p/1",
                "feed_url": "https://alphasignal.ai/feed.xml",
            },
            "newsletter",
        ),
        ({"kind": "email_story", "url": "https://x.example"}, "newsletter"),
        (
            {
                "kind": "article",
                "url": "https://huggingface.co/papers/2512.00001",
                "feed_url": "https://papers.takara.ai/api/feed",
            },
            "paper",
        ),
        ({"kind": "primary", "url": "https://arxiv.org/abs/2512.00001"}, "paper"),
        (
            {
                "kind": "article",
                "url": "https://github.com/ollama/ollama/releases/tag/v0.4.0",
                "feed_url": "https://github.com/ollama/ollama/releases.atom",
            },
            "ufficiale",
        ),
        (
            {
                "kind": "article",
                "url": "https://openai.com/index/x",
                "feed_url": "https://openai.com/news/rss.xml",
            },
            "ufficiale",
        ),
        (
            {
                "kind": "article",
                "url": "https://huggingface.co/blog/x",
                "feed_url": "https://huggingface.co/blog/feed.xml",
            },
            "ufficiale",
        ),
        (
            {
                "kind": "article",
                "url": "https://aws.amazon.com/blogs/machine-learning/x/",
                "feed_url": "https://aws.amazon.com/blogs/machine-learning/feed/",
            },
            "ufficiale",
        ),
        ({"kind": "primary", "url": "https://github.com/qwen/ocr"}, "ufficiale"),
        ({"kind": "primary", "url": "https://www.anthropic.com/news/x"}, "ufficiale"),
        (
            {
                "kind": "article",
                "url": "https://medium.com/@a/x",
                "feed_url": "https://medium.com/feed/tag/artificial-intelligence",
            },
            "altro",
        ),
        ({"kind": "primary", "url": "https://news.example/qwen"}, "altro"),
        ({"kind": "article", "url": "https://openai.com.evil.example/x"}, "altro"),
    ],
)
def test_source_category(source, category):
    assert source_category(source) == category


def test_safe_url_keeps_only_http_links():
    assert safe_url("https://a.example/x?y=1") == "https://a.example/x?y=1"
    assert safe_url(" http://a.example ") == "http://a.example"
    for url in ("javascript:alert(1)", "data:text/html,x", "//a.example", "", None, "a.example"):
        assert safe_url(url) == ""


def test_render_pdf(data):
    try:
        import weasyprint  # noqa: F401
    except (ImportError, OSError) as exc:  # OSError: installed, but Pango is missing
        pytest.skip(f"WeasyPrint not usable here: {exc}")
    pdf = render_pdf(render_report_html(data))
    assert pdf.startswith(b"%PDF")


@pytest.mark.parametrize("stale", ["error", "hash", "sources"])
def test_outdated_explanation_is_not_shown(factory, cfg, stale):
    build(factory, cfg)
    with factory.begin() as session:
        event = session.scalar(select(Event).where(Event.slug == "qwen-ocr"))
        if stale == "error":
            event.state = "error"
        elif stale == "hash":
            event.input_hash = "0" * 64
        else:
            # A new item joined the event after the explanation: the numbering changed.
            item = add_item(session, cfg, "z", "Qwen OCR early leak", 0.7, "https://leak.example")
            session.add(EventItem(item_id=item.id, event_id=event.id, week=WEEK, rank=0))
    with factory() as session:
        data = report_data(session, cfg, {}, WEEK)
    [event] = data["events"]
    assert event["sections"] == [] and not event["explained"]
    assert event["one_liner"] == EXPLANATION["one_liner"]
    html = render_report_html(data)
    keys = keys_of(html).keys
    assert "evento-1.nota" in keys and "evento-1.sintesi" in keys
    assert not any(k.startswith("evento-1.cosa-e") for k in keys)
    assert "Spiegazione non ancora aggiornata" in html and 'class="cit"' not in html


def test_event_with_news_in_two_weeks(factory, cfg):
    build(factory, cfg)
    with factory.begin() as session:
        item = add_item(
            session,
            cfg,
            "w50",
            "Qwen OCR 2 announced",
            0.95,
            "https://openai.com/index/qwen-ocr-2",
            kind="article",
        )
        item.published_at = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)  # W50, Wednesday
        official(session, item)
    llm = FakeLLM([{"slug": "qwen-ocr", "title": TITLE, "items": [1]}])
    build_week(factory, cfg, llm, {}, "2026-W50", read=fake_read)
    with factory() as session:
        data = report_data(session, cfg, {}, "2026-W50")
        previous = report_data(session, cfg, {}, WEEK)
    [event] = data["events"]
    # Full list (citations are numbered on it): W49 items, the W50 item, primary sources.
    titles = [s["title"] for s in event["sources"]]
    assert titles[:3] == ["Qwen OCR released", "Qwen OCR benchmark", "Qwen OCR 2 announced"]
    assert [s["other_week"] for s in event["sources"][:3]] == ["precedente", "precedente", ""]
    assert all(not s["other_week"] for s in event["sources"][3:])  # primary sources
    # Counts and categories: only the W50 news.
    assert data["stats"] == {"events": 1, "sources": 1, "official_events": 1}
    assert event["categories"] == ["ufficiale"]
    assert event["explained"]  # explained again on the new list
    html = render_report_html(data)
    keys = keys_of(html).keys
    assert {"evento-1.fonti.fonte-1.settimana", "evento-1.fonti.fonte-2.settimana"} <= set(keys)
    assert "evento-1.fonti.fonte-3.settimana" not in keys
    assert "settimana precedente" in html
    # Seen from W49, the W50 item comes from the following week.
    assert previous["events"][0]["sources"][2]["other_week"] == "successiva"
    assert previous["stats"]["sources"] == 3


def test_primary_sources_are_labelled_but_not_counted(factory, cfg):
    # Without the OpenAI News item the only official source is the GitHub README, a primary
    # source: labelled "ufficiale" on its row, but the event does not count as official.
    seed(factory, cfg)
    llm = FakeLLM([{"slug": "qwen-ocr", "title": TITLE, "items": [1, 2]}])
    build_week(factory, cfg, llm, {}, WEEK, read=fake_read)
    with factory() as session:
        data = report_data(session, cfg, {}, WEEK)
    [event] = data["events"]
    readme = next(s for s in event["sources"] if s["url"] == "https://github.com/qwen/ocr")
    assert readme["category"] == "ufficiale" and not readme["in_week"]
    assert all(s["category"] != "ufficiale" for s in event["sources"] if s["in_week"])
    assert "ufficiale" not in event["categories"]
    assert data["stats"]["official_events"] == 0
    assert "fonte ufficiale" not in data["brief"]


def test_citations_never_enter_links_or_code():
    html = _rich("Vedi [spec](https://example.com/api?ids[1]=x) e `ids[2]` [1].", _citation(1, 3))
    assert '<a href="https://example.com/api?ids[1]=x">spec</a>' in html
    assert "<code>ids[2]</code>" in html
    assert html.count('class="cit"') == 1 and 'href="#evento-1-fonte-1"' in html


def test_digit_label_before_parentheses_is_a_citation_not_a_link():
    html = _rich("modello [2](v1.2)", _citation(1, 3))
    cit = '<a class="cit" href="#evento-1-fonte-2">[2]</a>'
    assert html == f'<p>modello<span class="cit-gruppo"> {cit}</span>(v1.2)</p>'


def test_fenced_code_block_is_kept_as_written():
    text = "Installa [1]:\n```bash\n# installa\npip install foo <x>\n- non elenco\n```\n- voce [2]"
    html = _rich(text, _citation(1, 3))
    assert "<pre><code># installa\npip install foo &lt;x&gt;\n- non elenco</code></pre>" in html
    assert "<ul><li>voce" in html and html.count("<li>") == 1
    assert html.startswith("<p>Installa") and html.count('class="cit"') == 2
    # Not closed: the block runs to the end of the text; [1] inside it is not a citation.
    assert _rich("```\nuv run x [1]\n  indentato", _citation(1, 3)) == (
        "<pre><code>uv run x [1]\n  indentato</code></pre>"
    )


def test_paragraph_lines_are_joined_before_citations():
    html = _rich("Prima riga\n[2] seconda riga.", _citation(1, 3))
    cit = '<a class="cit" href="#evento-1-fonte-2">[2]</a>'
    assert f'<p>Prima riga<span class="cit-gruppo"> {cit}</span> seconda riga.</p>' == html


def test_markdown_link_urls_unescaped_once_and_balanced_parentheses():
    html = _rich(
        "[a](https://a.example/?x=1&amp;y=2) e [Foo](https://en.wikipedia.org/wiki/Foo_(bar)).",
        _citation(1, 3),
    )
    assert '<a href="https://a.example/?x=1&amp;y=2">a</a>' in html and "&amp;amp;" not in html
    assert '<a href="https://en.wikipedia.org/wiki/Foo_(bar)">Foo</a>.' in html


def test_report_keeps_sections_after_llm_model_change(factory, cfg):
    build(factory, cfg)
    cfg.llm_model = "un-altro-modello"
    with factory() as session:
        data = report_data(session, cfg, {}, WEEK)
        assert data["events"][0]["explained"] and data["events"][0]["sections"]
        # The digest model too may change: the model saved with the explanation decides.
        session.scalar(select(Digest)).model = "ancora-un-altro"
        assert report_data(session, cfg, {}, WEEK)["events"][0]["sections"]


def test_report_without_saved_model_uses_the_digest_model(factory, cfg):
    build(factory, cfg)
    original = cfg.llm_model
    with factory.begin() as session:
        session.scalar(select(Event)).model = None
        session.scalar(select(Digest)).model = original
    cfg.llm_model = "un-altro-modello"
    with factory() as session:
        assert report_data(session, cfg, {}, WEEK)["events"][0]["sections"]
    with factory.begin() as session:
        session.scalar(select(Digest)).model = "sconosciuto"
    with factory() as session:
        # Not rebuildable from any known model: sections hidden, one-liner kept.
        [event] = report_data(session, cfg, {}, WEEK)["events"]
        assert event["sections"] == [] and event["one_liner"]


def test_report_hides_sections_when_sources_change(factory, cfg):
    build(factory, cfg)
    cfg.llm_model = "un-altro-modello"
    with factory.begin() as session:
        session.scalar(select(Event)).title = "Titolo cambiato"
    with factory() as session:
        assert report_data(session, cfg, {}, WEEK)["events"][0]["sections"] == []
