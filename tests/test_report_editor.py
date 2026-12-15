"""Annotated report preview (Design > PDF): screen-only CSS and the inline note editor."""

import json
import re

from knowledge_rag.report import render_report_html
from knowledge_rag.report_editor import NEW_TAB, annotated_report_html, preview_style

WEEK = "2026-W49"
DATA = {
    "week": WEEK,
    "title": "Radar — settimana 49",
    "week_title": "settimana 49",
    "stats": {"events": 0, "sources": 0, "official_events": 0},
    "brief": "Nessuna novità rilevante questa settimana.",
    "timeline": [],
    "events": [],
    "others": [],
}


def _script(html):
    [script] = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    return script


def _week_literal(script):
    match = re.search(r"^const REPORT_WEEK = (.*);$", script, flags=re.M)
    return match.group(1)


def test_script_and_style_are_added_once():
    html = render_report_html(DATA)
    annotated = annotated_report_html(html, WEEK)
    assert annotated.count("<script") == 1 and annotated.count("</script>") == 1
    assert annotated.count('<style media="screen">') == 1
    # Style in the head, script at the end of the body.
    assert annotated.index('<style media="screen">') < annotated.index("</head>")
    assert annotated.index("</script>") < annotated.index("</body>")
    assert json.loads(_week_literal(_script(annotated))) == WEEK
    assert "attachShadow" in _script(annotated)


def test_dangerous_week_cannot_leave_the_script():
    week = '</script><script>alert(1)</script><!-- & "x" \u2028'
    annotated = annotated_report_html(render_report_html(DATA), week)
    assert annotated.count("</script>") == 1 and annotated.count("<script") == 1
    assert "<!--" not in annotated
    literal = _week_literal(_script(annotated))
    assert not set("<>&\u2028") & set(literal)
    assert json.loads(literal) == week


def test_print_css_is_unchanged():
    html = render_report_html(DATA)
    annotated = annotated_report_html(html, WEEK)
    script = "<script>" + _script(annotated) + "</script>\n"
    # Removing the additions gives back the report exactly (report.css included).
    original = annotated.replace(preview_style(), "").replace(script, "")
    original = original.replace(NEW_TAB, '<a href="')
    assert original == html
    # Every added rule sits inside one @media screen block.
    css = re.sub(r"/\*.*?\*/", "", preview_style(), flags=re.S)
    css = css.removeprefix('<style media="screen">').removesuffix("</style>\n").strip()
    assert css.startswith("@media screen {")
    depth = 0
    for position, char in enumerate(css):
        depth += {"{": 1, "}": -1}.get(char, 0)
        if depth == 0 and char == "}":
            assert position == len(css) - 1, "rules outside @media screen"
    assert depth == 0


def test_external_links_open_in_a_new_tab():
    data = dict(
        DATA,
        others=[
            {
                "title": "Notizia",
                "url": "https://example.com/a?b=1&c=2",
                "source": "Feed",
                "summary": "",
                "category": "altro",
            }
        ],
    )
    html = render_report_html(data)
    annotated = annotated_report_html(html, WEEK)
    links = re.findall(r"<a [^>]*>", annotated)
    external = [a for a in links if 'href="http' in a]
    internal = [a for a in links if 'href="#' in a]
    assert external and internal  # the other news, and the contents' "#altre"
    assert all('target="_blank"' in a and 'rel="noopener noreferrer"' in a for a in external)
    assert not any("target=" in a for a in internal)  # anchors keep scrolling the page
    assert "target=" not in html  # the PDF's HTML is untouched
