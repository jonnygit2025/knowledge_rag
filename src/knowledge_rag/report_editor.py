"""Annotated preview of the weekly report for the app's Design > PDF page.

The report's HTML (render_report_html) gets two additions, never used for the PDF:

- preview.css: an A4 sheet on a grey desk with a band at each PDF page break and the
  editor's outlines; the whole file is one `@media screen` block, so print is unchanged;
- external links get target="_blank" (a click must not replace the preview);
- editor.js: the note editor (Shadow DOM interface), in one inline script because the
  preview runs in a data: iframe, where relative imports and external files do not load.

The only data passed to the script is the week, as a JSON string that cannot close the tag.
"""

import json
import re
from importlib import resources

# Characters escaped in JSON written inside an inline script: no </script>, no <!--, no
# line separators (U+2028/U+2029 end a line in old JavaScript engines).
SCRIPT_ESCAPES = {
    "<": "\\u003c",
    ">": "\\u003e",
    "&": "\\u0026",
    "\u2028": "\\u2028",
    "\u2029": "\\u2029",
}

# External links (sources, other news) open in a new tab in the preview: following them
# inside the iframe would replace the preview and lose the notes. Internal anchors
# (#evento-1) keep scrolling the page. The PDF never gets this attribute.
EXTERNAL_LINK = re.compile(r'<a href="(?=https?://)')
NEW_TAB = '<a target="_blank" rel="noopener noreferrer" href="'


def _asset(name):
    return (
        resources.files("knowledge_rag").joinpath("report_assets", name).read_text(encoding="utf-8")
    )


def _script_literal(value):
    """A JSON value safe inside an inline <script>."""
    text = json.dumps(value, ensure_ascii=False)
    for char, escaped in SCRIPT_ESCAPES.items():
        text = text.replace(char, escaped)
    return text


def preview_style():
    return f'<style media="screen">\n{_asset("preview.css")}</style>\n'


def editor_script(week):
    code = _asset("editor.js")
    if "</script" in code.lower():
        raise ValueError("editor.js must not contain </script>")
    return f"<script>\nconst REPORT_WEEK = {_script_literal(str(week))};\n{code}</script>\n"


def annotated_report_html(html, week):
    """The report's HTML with the screen-only preview style, the note editor and external
    links opening in a new tab."""
    if "</head>" not in html or "</body>" not in html:
        raise ValueError("Not a complete report document")
    html = EXTERNAL_LINK.sub(NEW_TAB, html)
    head, _, rest = html.rpartition("</head>")
    html = head + preview_style() + "</head>" + rest
    body, _, rest = html.rpartition("</body>")
    return body + editor_script(week) + "</body>" + rest
