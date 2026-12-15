"""Digest e-mail with the PDF report attached (config `report.email_pdf`)."""

import smtplib
from html.parser import HTMLParser

import pytest
from sqlalchemy import func, select
from test_report import EXPLANATION, TITLE, WEEK, build
from typer.testing import CliRunner

import knowledge_rag.cli as cli
import knowledge_rag.report_email as report_email
import knowledge_rag.weekly as weekly
from knowledge_rag.models import Notification
from knowledge_rag.report import report_data
from knowledge_rag.report_email import compose, email_parts, report_settings
from knowledge_rag.weekly import build_message, digest_email, send_digest

ON = {"report": {"email_pdf": True}}
# Rows carry no style: cells do (Outlook ignores most styles on <tr>).
NO_STYLE = {"html", "head", "meta", "title", "br", "tr"}


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.unstyled, self.hrefs = [], [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if tag not in NO_STYLE and not attrs.get("style"):
            self.unstyled.append(tag)
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


def tags_of(html):
    parser = Tags()
    parser.feed(html)
    return parser


@pytest.fixture()
def mail_cfg(factory, cfg):
    cfg.smtp_host, cfg.mail_to = "smtp.example", "a@example.com"
    cfg.radar_public_url = "https://github.com/o/r/blob/main/radar"
    build(factory, cfg)
    return cfg


def fake_pdf(html):
    return b"%PDF-1.7 fake", 4


def test_report_settings_default_off():
    assert report_settings({}) == {"email_pdf": False}
    assert report_settings(None) == {"email_pdf": False}
    assert report_settings(ON) == {"email_pdf": True}


def test_email_html_is_table_layout_with_inline_styles(factory, mail_cfg):
    with factory() as session:
        data = report_data(session, mail_cfg, {}, WEEK)
    subject, text, html = email_parts(data, mail_cfg, pages=4)
    parser = tags_of(html)
    assert "table" in parser.tags and parser.unstyled == []
    assert not {"style", "script", "img", "link"} & set(parser.tags)
    assert "max-width:600px" in html and "oklch" not in html
    assert "#b6341f" in html  # vermilion accent in hex
    assert subject == data["title"]
    assert ">Radar AI</div>" in html and "settimana 49 (30 novembre – 6 dicembre 2026)</h1>" in html
    assert text.startswith("Radar AI · settimana 49 (30 novembre – 6 dicembre 2026)\n")
    # Same numbers as the PDF: 1 event, 3 sources, 1 with an official source.
    assert data["stats"] == {"events": 1, "sources": 3, "official_events": 1}
    assert "1 evento · 3 fonti · 1 con fonte ufficiale" in text
    for value, label in ((1, "evento"), (3, "fonti"), (1, "con fonte ufficiale")):
        assert f">{value}</div>" in html and f">{label}</div>" in html
    # Everything is escaped, in the title and in the one-liner.
    assert "<OCR>" not in html and "&lt;OCR&gt; &amp; &quot;amici&quot;" in html
    assert "<breve>" not in html and "Riga &lt;breve&gt;" in html
    assert TITLE in text and EXPLANATION["one_liner"] in text
    assert "Il report completo è in allegato (PDF, 4 pagine)." in html
    assert "Il report completo è in allegato (PDF, 4 pagine)." in text
    assert "https://github.com/o/r/blob/main/radar/digests/2026-W49.md" in parser.hrefs
    assert "https://github.com/o/r/blob/main/radar/digests/2026-W49.md" in text


def test_email_without_attachment_or_safe_link(factory, mail_cfg):
    mail_cfg.radar_public_url = "javascript:alert(1)"
    with factory() as session:
        data = report_data(session, mail_cfg, {}, WEEK)
    _, text, html = email_parts(data, mail_cfg, pages=None)
    assert "allegato" not in html and "allegato" not in text
    assert tags_of(html).hrefs == [] and "javascript" not in html + text


def test_send_digest_attaches_the_pdf(factory, mail_cfg, monkeypatch):
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    sent = []

    def sender(cfg, recipients, subject, text, html, attachments=()):
        sent.append(build_message(cfg, recipients, subject, text, html, attachments))

    assert send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON) == {
        "sent": 1,
        "skipped": 0,
    }
    [message] = sent
    assert message["Subject"].startswith("Radar — settimana 49")
    assert message.get_content_type() == "multipart/mixed"
    [attachment] = list(message.iter_attachments())
    assert attachment.get_filename() == "Radar-2026-W49.pdf"
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_content() == b"%PDF-1.7 fake"
    html = message.get_body(("html",)).get_content()
    assert "(PDF, 4 pagine)" in html and "<table" in html
    assert "(PDF, 4 pagine)" in message.get_body(("plain",)).get_content()
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "sent" and note.last_error is None


def test_pdf_failure_sends_without_attachment(factory, mail_cfg, monkeypatch, caplog):
    def broken(html):
        raise RuntimeError("weasyprint esploso")

    monkeypatch.setattr(report_email, "render_pdf_pages", broken)
    sent = []

    def sender(cfg, recipients, subject, text, html):  # old signature: no attachments
        sent.append((text, html))

    result = send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)
    assert result["sent"] == 1 and "weasyprint esploso" in result["pdf_error"]
    [(text, html)] = sent
    assert "allegato" not in text and "allegato" not in html and "<table" in html
    assert "weasyprint esploso" in caplog.text
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "sent"
        assert note.last_error == "PDF non allegato: RuntimeError: weasyprint esploso"


@pytest.mark.parametrize("config", [None, {}, {"report": {"email_pdf": False}}])
def test_email_pdf_off_keeps_the_digest_email(factory, mail_cfg, monkeypatch, config):
    def no_pdf(html):
        raise AssertionError("the PDF must not be rendered")

    monkeypatch.setattr(report_email, "render_pdf_pages", no_pdf)
    sent = []

    def sender(cfg, recipients, subject, text, html):
        sent.append((subject, text, html))

    send_digest(factory, mail_cfg, WEEK, sender=sender, config=config)
    with factory() as session:
        assert sent == [digest_email(session, mail_cfg, WEEK)]


def test_build_message_without_attachments_is_alternative(mail_cfg):
    message = build_message(mail_cfg, ["a@example.com"], "s", "testo", "<p>html</p>")
    assert message.get_content_type() == "multipart/alternative"
    assert list(message.iter_attachments()) == []


def test_compose_renders_a_real_pdf(factory, mail_cfg):
    with factory() as session:
        mail = compose(session, mail_cfg, ON, WEEK)
    [(name, pdf, mime)] = mail["attachments"]
    assert name == "Radar-2026-W49.pdf" and mime == "application/pdf"
    assert pdf.startswith(b"%PDF") and mail["pages"] >= 1 and mail["pdf_error"] is None
    assert f"PDF, {mail['pages']} pagin" in mail["html"]


def test_email_preview_writes_files_and_sends_nothing(factory, mail_cfg, monkeypatch, tmp_path):
    def no_smtp(*args, **kwargs):
        raise AssertionError("email-preview must not send")

    monkeypatch.setattr(weekly.smtplib, "SMTP", no_smtp)
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    monkeypatch.setattr(cli, "settings", lambda: mail_cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    out = tmp_path / "preview"
    runner = CliRunner()
    result = runner.invoke(cli.app, ["email-preview", "--week", WEEK, "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in out.iterdir()) == ["2026-W49-email.html", "2026-W49-email.txt"]
    assert "allegato" not in (out / "2026-W49-email.html").read_text(encoding="utf-8")

    result = runner.invoke(
        cli.app, ["email-preview", "--week", WEEK, "--out", str(out), "--with-pdf"]
    )
    assert result.exit_code == 0, result.output
    assert (out / "Radar-2026-W49.pdf").read_bytes() == b"%PDF-1.7 fake"
    assert "(PDF, 4 pagine)" in (out / "2026-W49-email.txt").read_text(encoding="utf-8")

    # report.email_pdf in config.yaml asks for the PDF too.
    (out / "Radar-2026-W49.pdf").unlink()
    mail_cfg.config_file.write_text("report:\n  email_pdf: true\n", encoding="utf-8")
    result = runner.invoke(cli.app, ["email-preview", "--week", WEEK, "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert (out / "Radar-2026-W49.pdf").exists()
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Notification)) == 0


def test_new_email_error_falls_back_to_the_digest_email(factory, mail_cfg, monkeypatch):
    def broken(*args):
        raise KeyError("report_data rotto")

    monkeypatch.setattr(report_email, "report_data", broken)
    sent = []

    def sender(cfg, recipients, subject, text, html):
        sent.append((subject, text, html))

    result = send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)
    assert result["sent"] == 1 and "report_data rotto" in result["pdf_error"]
    with factory() as session:
        assert sent == [digest_email(session, mail_cfg, WEEK)]
        note = session.scalar(select(Notification))
        assert note.state == "sent" and "email con PDF non generata" in note.last_error


def test_failed_send_with_attachment_is_retried_without(factory, mail_cfg, monkeypatch):
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    sent = []

    def sender(cfg, recipients, subject, text, html, attachments=()):
        if attachments:
            raise smtplib.SMTPDataError(552, b"message size exceeds fixed maximum")
        sent.append((text, html))

    result = send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)
    assert result["sent"] == 1 and "552" in result["pdf_error"]
    [(text, html)] = sent
    assert "<table" in html and "allegato" not in text and "allegato" not in html
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "sent" and "invio con allegato fallito" in note.last_error


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPSenderRefused(552, b"5.3.4 message size exceeds limit", "radar@example"),
        smtplib.SMTPDataError(554, b"5.3.4 Message size exceeds fixed maximum"),
    ],
)
def test_size_refusals_are_retried_without_attachment(factory, mail_cfg, monkeypatch, error):
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    calls = []

    def sender(cfg, recipients, subject, text, html, attachments=()):
        calls.append(bool(attachments))
        if attachments:
            raise error

    assert send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)["sent"] == 1
    assert calls == [True, False]


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
        OSError("connection refused"),
        smtplib.SMTPDataError(554, b"5.7.1 Message rejected as spam"),
        smtplib.SMTPRecipientsRefused({"a@example.com": (550, b"no such user")}),
    ],
)
def test_other_send_errors_are_not_retried(factory, mail_cfg, monkeypatch, error):
    # The message may already be delivered (e.g. connection dropped after DATA): a retry
    # without the PDF could send a second copy.
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    calls = []

    def sender(cfg, recipients, subject, text, html, attachments=()):
        calls.append(bool(attachments))
        raise error

    with pytest.raises(type(error)):
        send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)
    assert calls == [True]
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "error" and note.sent_at is None
        assert note.last_error.startswith(type(error).__name__)


def test_failed_retry_without_attachment_is_an_error(factory, mail_cfg, monkeypatch):
    monkeypatch.setattr(report_email, "render_pdf_pages", fake_pdf)
    calls = []

    def sender(cfg, recipients, subject, text, html, attachments=()):
        calls.append(bool(attachments))
        if attachments:
            raise smtplib.SMTPDataError(552, b"message size exceeds fixed maximum")
        raise OSError("connection refused")

    with pytest.raises(OSError):
        send_digest(factory, mail_cfg, WEEK, sender=sender, config=ON)
    assert calls == [True, False]
    with factory() as session:
        note = session.scalar(select(Notification))
        assert note.state == "error" and "connection refused" in note.last_error


def test_send_digest_command_survives_a_broken_config(factory, mail_cfg, monkeypatch):
    mail_cfg.config_file.write_text("report: [email_pdf: true\n", encoding="utf-8")  # bad YAML
    calls = []

    def fake_send(factory_, cfg, week, force=False, config="missing"):
        calls.append(config)
        return {"sent": 1, "skipped": 0}

    monkeypatch.setattr(cli, "settings", lambda: mail_cfg)
    monkeypatch.setattr(cli, "session_factory", lambda: factory)
    monkeypatch.setattr(cli, "send_digest", fake_send)
    result = CliRunner().invoke(cli.app, ["send-digest", "--week", WEEK])
    assert result.exit_code == 0, result.output
    assert calls == [None]  # the plain digest e-mail still goes out
    assert "config.yaml non leggibile" in result.output and "Inviati: 1" in result.output


@pytest.mark.parametrize("value", ["false", "no", "true", 1, 0, None])
def test_report_settings_accepts_only_booleans(value):
    with pytest.raises(ValueError, match="report.email_pdf"):
        report_settings({"report": {"email_pdf": value}})


def test_invalid_config_sends_the_digest_email(factory, mail_cfg, monkeypatch, caplog):
    def no_pdf(html):
        raise AssertionError("the PDF must not be rendered")

    monkeypatch.setattr(report_email, "render_pdf_pages", no_pdf)
    sent = []

    def sender(cfg, recipients, subject, text, html):
        sent.append((subject, text, html))

    config = {"report": {"email_pdf": "false"}}
    result = send_digest(factory, mail_cfg, WEEK, sender=sender, config=config)
    assert result["sent"] == 1 and "report.email_pdf" in result["pdf_error"]
    assert "report.email_pdf" in caplog.text
    with factory() as session:
        assert sent == [digest_email(session, mail_cfg, WEEK)]
