"""Pure-function tests for the radar: no database, no network."""

from datetime import UTC, datetime

import pytest

from knowledge_rag.costs import cost_eur, cost_usd, price_for
from knowledge_rag.enrichment import EnrichmentError, parse_enrichment, prefilter, user_prompt
from knowledge_rag.feeds import (
    clean_url,
    parse_feed,
    parse_library_note,
    parse_since,
    split_issue,
    strip_html,
)

RSS = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>T</title><link>https://example.com</link><description>d</description>
<item><title><![CDATA[OpenAI solves matrix math, SWE-2.1]]></title>
<link>https://tldr.tech/ai/2026-11-25</link>
<guid isPermaLink="true">https://tldr.tech/ai/2026-11-25</guid>
<pubDate>Wed, 25 Nov 2026 00:00:00 GMT</pubDate></item>
<item><title>Repo &amp; model</title><link>https://alphasignal.ai/repo/x?utm_source=rss</link>
<guid isPermaLink="false">abc</guid><description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description>
<category>repo</category><pubDate>Thu, 26 Nov 2026 18:18:36 +0000</pubDate></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>A</title>
<entry><id>tag:x,1</id><title>Release v2</title>
<link rel="alternate" href="https://github.com/o/r/releases/tag/v2"/>
<updated>2026-11-20T10:00:00Z</updated><content type="html">&lt;p&gt;Notes&lt;/p&gt;</content></entry>
</feed>"""

ISSUE = """
<html><body><h1>TLDR AI 2026-11-25</h1>
<h3><a href="https://sponsor.example/?utm_source=tldrai">Buy this (Sponsor)</a></h3><p>ad</p>
<div>🚀</div><h3>Headlines &amp; Launches</h3>
<h3><a href="https://cognition.com/blog/swe-2-1?utm_source=tldrai">Cognition's SWE-2.1 (3 minute read)</a></h3>
<p>Cognition released SWE-2.1, a coding agent.</p>
<h3><a href="https://claude.com/x?utm_source=tldrai">Claude Artifacts Become Apps (3 minute read)</a></h3>
<div>Artifacts can be installed as desktop apps.</div>
<h3><a href="https://form.example">Survey (2 minute form)</a></h3><p>f</p>
<script>var a = "<h3>no</h3>";</script>
</body></html>"""


def test_parse_rss_and_atom():
    entries = parse_feed(RSS)
    assert [e["guid"] for e in entries] == ["https://tldr.tech/ai/2026-11-25", "abc"]
    assert entries[0]["published_at"] == datetime(2026, 11, 25, tzinfo=UTC)
    assert entries[1]["title"] == "Repo & model"
    assert strip_html(entries[1]["summary"]) == "Hello world"
    assert entries[1]["categories"] == ["repo"]
    atom = parse_feed(ATOM)
    assert atom[0]["link"] == "https://github.com/o/r/releases/tag/v2"
    assert atom[0]["published_at"].year == 2026


def test_feed_rejects_entities_and_unknown_formats():
    with pytest.raises(ValueError):
        parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>')
    with pytest.raises(ValueError):
        parse_feed(b"<html></html>")


def test_split_issue_keeps_stories_and_drops_sponsors():
    stories = split_issue(ISSUE)
    assert [s["title"] for s in stories] == ["Cognition's SWE-2.1", "Claude Artifacts Become Apps"]
    assert stories[0]["url"] == "https://cognition.com/blog/swe-2-1"
    assert stories[0]["section"] == "Headlines & Launches"
    assert stories[0]["read_minutes"] == 3
    assert "coding agent" in stories[0]["summary"]


def test_split_issue_handles_heading_inside_link():
    # Current tldr.tech layout: the whole <h3> sits inside the <a>.
    html = """<h3 class="text-center font-bold">Headlines &amp; Launches</h3>
    <a class="font-bold" href="https://blog.google/gemini-4-live/?utm_source=tldrai"><h3>Gemini 4 Live (7 minute read)</h3></a>
    <div>Google released a realtime voice model.</div>
    <a href="https://example.com/ad"><h3>Try our product (Sponsor)</h3></a>
    <a href="https://tldr.tech/community/intro?utm_source=tldrai"><h3>Join 4,700 builders</h3></a>"""
    stories = split_issue(html)
    assert [s["title"] for s in stories] == ["Gemini 4 Live"]
    assert stories[0]["url"] == "https://blog.google/gemini-4-live/"
    assert stories[0]["section"] == "Headlines & Launches"
    assert stories[0]["read_minutes"] == 7
    assert "voice model" in stories[0]["summary"]


def test_clean_url_removes_only_tracking():
    assert clean_url("https://x.com/a?utm_source=t&id=3#f") == "https://x.com/a?id=3"
    assert clean_url("") == ""


def test_library_header():
    meta = parse_library_note(
        "data 10/10/2026\n\nlink :  https://www.youtube.com/watch?v=LlwhNla5eQg&list=WL&t=491s\n\n"
        "# Anthropic Just Dropped Claude Motion\n\ntext"
    )
    assert meta["published_at"] == datetime(2026, 10, 10, tzinfo=UTC)
    assert meta["url"].startswith("https://www.youtube.com/watch?v=LlwhNla5eQg")
    assert meta["title"] == "Anthropic Just Dropped Claude Motion"
    empty = parse_library_note("# Solo titolo\nNessuna data")
    assert empty["published_at"] is None and empty["url"] == ""


def test_parse_since():
    assert parse_since("2026-01-01") == datetime(2026, 1, 1, tzinfo=UTC)
    assert parse_since(None) is None


def test_costs_haiku_tiers():
    price = price_for("claude-haiku-5-5")
    assert cost_usd(price, 50_000, 0) == pytest.approx(0.005)
    assert cost_usd(price, 0, 1_000_000) == pytest.approx(0.50)
    # Above 100K input tokens the whole request uses the long-prompt rate.
    assert cost_usd(price, 200_000, 0) == pytest.approx(0.10)
    assert cost_eur(price, {"input_tokens": 2000, "output_tokens": 400}, 1.0) == pytest.approx(
        0.0004
    )
    assert price_for("unknown") is None
    assert price_for("qwen", {"qwen": {"input": 0, "output": 0}}) == {"input": 0, "output": 0}


def test_parse_enrichment_validates_and_drops_invented_urls():
    source = "Guarda https://github.com/o/r per i dettagli"
    output = (
        'Ecco: {"summary_it": "Nuovo repo.", "novelty": "announcement", "topics": ["agenti"],'
        ' "entities": [{"name": "r", "type": "library", "url": "https://github.com/o/r"},'
        ' {"name": "x", "type": "weird", "url": "https://invented.example"}],'
        ' "main_entity": "r", "relevance": 1.7, "relevance_reason": "utile"} fine'
    )
    value = parse_enrichment(output, source)
    assert value["relevance"] == 1.0
    assert value["entities"][0]["url"] == "https://github.com/o/r"
    assert value["entities"][1] == {"name": "x", "type": "other", "url": None}
    with pytest.raises(EnrichmentError):
        parse_enrichment("nessun json")
    with pytest.raises(EnrichmentError):
        parse_enrichment('{"novelty": "update"}')


def test_prefilter_rules():
    interests = {"keywords": ["agent", "robot"], "exclude": ["crypto"]}
    article = {"kind": "article", "title": "New robot arm", "text": "x" * 300}
    assert prefilter(article, interests, min_chars=100)[0]
    assert not prefilter({**article, "title": "Crypto robot"}, interests)[0]
    assert not prefilter({**article, "title": "Cooking"}, interests)[0]
    assert prefilter({**article, "kind": "video", "title": "Cooking"}, interests)[0]
    assert not prefilter({**article, "text": "short"}, interests, min_chars=100)[0]


def test_user_prompt_truncates_long_sources():
    prompt = user_prompt({"text": "a" * 20_000, "title": "T"})
    assert "[...testo troncato...]" in prompt and len(prompt) < 13_000
