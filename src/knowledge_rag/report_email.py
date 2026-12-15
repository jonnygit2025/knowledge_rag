"""Digest e-mail with the weekly PDF report attached (config.yaml `report.email_pdf`).

Off by default: `send_digest` keeps the plain digest e-mail (`weekly.digest_email`) until
`report.email_pdf: true`. When on, the e-mail is a short HTML introduction built from
`report_data` (the same numbers as the PDF) and the PDF is attached, rendered in memory
and never written to disk. If the PDF cannot be rendered the e-mail still goes out, without
the attachment and without the line announcing it; the error is returned to the caller.

The HTML targets Gmail and Outlook: nested tables, inline styles on every element, at most
600px wide, no external CSS, no remote images, no JavaScript. Colours are the hex
equivalents of the report's oklch palette (e-mail clients do not support oklch).
"""

from html import escape

from knowledge_rag.report import render_pdf_pages, render_report_html, report_data, safe_url
from knowledge_rag.weekly import public_link

REPORT_DEFAULTS = {"email_pdf": False}
BRIEF_TITLES = 3
PDF_MIME = "application/pdf"

# report.css oklch tokens converted to sRGB hex.
PAPER = "#fefcf9"
INK = "#191d24"
INK_2 = "#43484f"
INK_3 = "#5f636a"
RULE = "#d1d4da"
TINT = "#f5f3ef"
ACCENT = "#b6341f"  # oklch(52% 0.17 32), vermilion
LINK = "#1d3e66"
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "Arial, Helvetica, sans-serif"


def report_settings(config):
    """The `report:` section of config.yaml with defaults (unknown keys are ignored)."""
    value = (config or {}).get("report") or {}
    if not isinstance(value, dict):
        raise ValueError("config.yaml: 'report' must be a mapping")
    settings = {}
    for key, default in REPORT_DEFAULTS.items():
        setting = value.get(key, default)
        # YAML strings like "false" or "no" are truthy: only real booleans are accepted.
        if not isinstance(setting, bool):
            raise ValueError(
                f"config.yaml: 'report.{key}' deve essere true o false, non {setting!r}"
            )
        settings[key] = setting
    return settings


def pdf_filename(week):
    return f"Radar-{week}.pdf"


def _pages_label(pages):
    if not pages:
        return "PDF"
    return f"PDF, {pages} " + ("pagina" if pages == 1 else "pagine")


def _plural(count, one, many):
    return f"{count} " + (one if count == 1 else many)


def _link(url, label, color=LINK):
    url = safe_url(url)
    if not url:
        return escape(label)
    return (
        f'<a href="{escape(url)}" style="color:{color};text-decoration:underline;">'
        f"{escape(label)}</a>"
    )


def _stat(value, label):
    return (
        f'<td width="33%" valign="top" style="padding:12px 8px;border-top:3px solid {ACCENT};'
        f'background-color:{TINT};font-family:{SANS};">'
        f'<div style="font-family:{SERIF};font-size:28px;line-height:32px;font-weight:bold;'
        f'color:{INK};">{value}</div>'
        f'<div style="font-size:12px;line-height:16px;color:{INK_2};padding-top:2px;">'
        f"{escape(label)}</div></td>"
    )


def _row(content, padding="0 24px 16px 24px"):
    return f'<tr><td style="padding:{padding};">{content}</td></tr>'


def _event_row(event, cfg):
    link = public_link(cfg, f"events/{event['slug']}/EVENT.md")
    one_liner = (
        f'<div style="font-size:14px;line-height:20px;color:{INK_2};padding-top:2px;">'
        f"{escape(event['one_liner'])}</div>"
        if event["one_liner"]
        else ""
    )
    return (
        f'<tr><td valign="top" width="28" style="padding:10px 8px 10px 0;'
        f"border-top:1px solid {RULE};font-family:{SERIF};font-size:18px;line-height:22px;"
        f'font-weight:bold;color:{ACCENT};">{event["number"]}</td>'
        f'<td style="padding:10px 0;border-top:1px solid {RULE};font-family:{SANS};">'
        f'<div style="font-size:16px;line-height:22px;font-weight:bold;color:{INK};">'
        f"{_link(link, event['title'], INK)}</div>{one_liner}</td></tr>"
    )


def email_parts(data, cfg, pages=None):
    """Subject, plain text and HTML of the e-mail; `pages` set means the PDF is attached."""
    week, stats, events = data["week"], data["stats"], data["events"]
    subject = data["title"]
    heading = f"Radar AI · {data['week_title']}"
    labels = [
        ("eventi", stats["events"], "evento", "eventi"),
        ("fonti", stats["sources"], "fonte", "fonti"),
        ("ufficiali", stats["official_events"], "con fonte ufficiale", "con fonte ufficiale"),
    ]
    brief = [e["title"] for e in events[:BRIEF_TITLES]]
    digest_link = safe_url(public_link(cfg, f"digests/{week}.md"))
    attached = pages is not None
    attachment_line = f"Il report completo è in allegato ({_pages_label(pages)})."

    # ---------------------------------------------------------------- plain text
    text = [heading, ""]
    text.append(
        " · ".join(f"{value} {one if value == 1 else many}" for _, value, one, many in labels)
    )
    text += ["", "In breve"]
    text += [f"- {title}" for title in brief] or ["- Nessuna novità rilevante questa settimana."]
    if events:
        text += ["", "Eventi"]
        for event in events:
            text.append(f"{event['number']}. {event['title']}")
            if event["one_liner"]:
                text.append(f"   {event['one_liner']}")
            link = safe_url(public_link(cfg, f"events/{event['slug']}/EVENT.md"))
            if link:
                text.append(f"   {link}")
    text.append("")
    if attached:
        text.append(attachment_line)
    if digest_link:
        text.append(f"Digest completo: {digest_link}")
    text += ["", "Radar AI · generato dal Knowledge RAG con i dati del radar."]

    # ---------------------------------------------------------------------- HTML
    stats_html = "".join(
        _stat(value, one if value == 1 else many)
        + ('<td width="8" style="font-size:0;line-height:0;">&nbsp;</td>' if n < 2 else "")
        for n, (_, value, one, many) in enumerate(labels)
    )
    brief_items = (
        "".join(
            f'<tr><td valign="top" style="padding:2px 8px 2px 0;color:{ACCENT};'
            f'font-family:{SANS};font-size:15px;line-height:22px;">&#8226;</td>'
            f'<td style="padding:2px 0;font-family:{SANS};font-size:15px;line-height:22px;'
            f'color:{INK};">{escape(title)}</td></tr>'
            for title in brief
        )
        if brief
        else f'<tr><td style="padding:2px 0;font-family:{SANS};font-size:15px;'
        f'line-height:22px;color:{INK};">Nessuna novità rilevante questa settimana.</td></tr>'
    )
    event_rows = "".join(_event_row(event, cfg) for event in events)
    closing = []
    if attached:
        closing.append(
            f'<p style="margin:0 0 8px 0;font-family:{SANS};font-size:15px;line-height:22px;'
            f'color:{INK};"><strong style="color:{ACCENT};">&#9632;</strong> '
            f"{escape(attachment_line)}</p>"
        )
    if digest_link:
        closing.append(
            f'<p style="margin:0;font-family:{SANS};font-size:15px;line-height:22px;'
            f'color:{INK};">{_link(digest_link, "Apri il digest completo")}</p>'
        )
    section_title = (
        f'style="margin:0 0 8px 0;font-family:{SANS};font-size:12px;line-height:16px;'
        f'letter-spacing:1px;text-transform:uppercase;font-weight:bold;color:{ACCENT};"'
    )
    body = [
        _row(
            f'<div style="font-family:{SANS};font-size:12px;line-height:16px;letter-spacing:1px;'
            f'text-transform:uppercase;font-weight:bold;color:{ACCENT};">Radar AI</div>'
            f'<h1 style="margin:4px 0 0 0;font-family:{SERIF};font-size:24px;line-height:30px;'
            f'font-weight:bold;color:{INK};">{escape(data["week_title"])}</h1>',
            "24px 24px 16px 24px",
        ),
        _row(
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"'
            f' style="border-collapse:collapse;"><tr>{stats_html}</tr></table>'
        ),
        _row(
            f"<p {section_title}>In breve</p>"
            '<table role="presentation" cellpadding="0" cellspacing="0" border="0"'
            f' style="border-collapse:collapse;">{brief_items}</table>'
        ),
    ]
    if events:
        body.append(
            _row(
                f"<p {section_title}>Eventi della settimana</p>"
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"'
                f' border="0" style="border-collapse:collapse;">{event_rows}</table>'
            )
        )
    if closing:
        body.append(_row("".join(closing)))
    body.append(
        _row(
            f'<p style="margin:0;font-family:{SANS};font-size:12px;line-height:18px;'
            f'color:{INK_3};">Radar AI · generato dal Knowledge RAG con i dati del radar. '
            "Le spiegazioni riassumono le fonti: verifica i dettagli negli originali.</p>",
            f"16px 24px 24px 24px;border-top:1px solid {RULE}",
        )
    )
    html = (
        '<!DOCTYPE html>\n<html lang="it">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(subject)}</title>\n</head>\n"
        f'<body style="margin:0;padding:0;background-color:{TINT};">\n'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"'
        f' style="border-collapse:collapse;background-color:{TINT};">'
        '<tr><td align="center" style="padding:24px 12px;">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"'
        f' style="width:100%;max-width:600px;border-collapse:collapse;'
        f'background-color:{PAPER};border:1px solid {RULE};">'
        f"{''.join(body)}</table></td></tr></table>\n</body>\n</html>\n"
    )
    return subject, "\n".join(text) + "\n", html


def compose(session, cfg, config, week, with_pdf=True):
    """The e-mail of the week, with the PDF attached when `with_pdf` and rendering works.

    Returns subject, text, html, attachments (list of (filename, bytes, mime)), pdf_error
    (None when the PDF was attached or not asked), the page count and the text and HTML
    without the attachment line (`text_without_pdf`, `html_without_pdf`).
    """
    data = report_data(session, cfg, config, week)
    attachments, pdf_error, pages = [], None, None
    if with_pdf:
        try:
            pdf, pages = render_pdf_pages(render_report_html(data))
            attachments.append((pdf_filename(week), pdf, PDF_MIME))
        except Exception as exc:  # any failure: the e-mail goes out without the PDF
            pdf_error, pages = f"{type(exc).__name__}: {str(exc)[:300]}", None
    subject, text, html = email_parts(data, cfg, pages if attachments else None)
    # Same e-mail without the attachment line, for a retry without the PDF.
    _, plain_text, plain_html = email_parts(data, cfg, None) if attachments else (0, text, html)
    return {
        "subject": subject,
        "text": text,
        "html": html,
        "attachments": attachments,
        "pdf_error": pdf_error,
        "pages": pages,
        "text_without_pdf": plain_text,
        "html_without_pdf": plain_html,
    }
