import socket
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select

from knowledge_rag.export import paragraphs
from knowledge_rag.ingestion.manual import parse_subtitles
from knowledge_rag.ingestion.web import UnsafeURL, canonical_url, public_addresses
from knowledge_rag.ingestion.youtube import (
    TranscriptUnavailable,
    YouTubeMetadata,
    parse_video_id,
)
from knowledge_rag.jobs import acquire_transcript, add_videos, sync_channels
from knowledge_rag.models import Document, Job, Video
from knowledge_rag.providers import BudgetExceeded, Providers


def test_subtitles_preserve_timing_and_remove_visible_timestamps():
    text = "WEBVTT\n\n00:00:12.000 --> 00:00:15.500\n<b>Qdrant</b> indicizza.\n\n"
    parsed = parse_subtitles(text)
    assert parsed == [{"text": "Qdrant indicizza.", "start": 12.0, "duration": 3.5}]
    with pytest.raises(ValueError):
        parse_subtitles("no timestamp")


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/", "http://10.0.0.1/"]
)
def test_private_sources_rejected(url):
    with pytest.raises(UnsafeURL):
        public_addresses(url)


def test_urls_preserve_query_and_reject_mixed_dns(monkeypatch):
    assert canonical_url("https://example.com/a?version=2#top") == "https://example.com/a?version=2"
    with pytest.raises(UnsafeURL):
        canonical_url("file:///etc/passwd")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(0, 0, 0, "", ("8.8.8.8", 443)), (0, 0, 0, "", ("127.0.0.1", 443))],
    )
    with pytest.raises(UnsafeURL):
        public_addresses("https://example.com")


def test_ipv4_addresses_come_first(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [
            (0, 0, 0, "", ("2a00:1450:4002:410::2003", 443, 0, 0)),
            (0, 0, 0, "", ("34.149.100.209", 443)),
        ],
    )
    assert public_addresses("https://deepmind.google") == [
        "34.149.100.209",
        "2a00:1450:4002:410::2003",
    ]


@pytest.mark.parametrize(
    "reference",
    [
        "wJ5ka-Wc0kw",
        "https://youtu.be/wJ5ka-Wc0kw?si=2MrX5pMq5KuxrI4i",
        "https://www.youtube.com/watch?v=wJ5ka-Wc0kw&t=30",
        "https://youtube.com/shorts/wJ5ka-Wc0kw?si=abc",
        "m.youtube.com/live/wJ5ka-Wc0kw",
    ],
)
def test_parse_video_id(reference):
    assert parse_video_id(reference) == "wJ5ka-Wc0kw"


@pytest.mark.parametrize("reference", ["https://example.com/watch?v=wJ5ka-Wc0kw", "abc", ""])
def test_parse_video_id_rejects_other_links(reference):
    with pytest.raises(ValueError):
        parse_video_id(reference)


class SingleVideos:
    def __init__(self, live=()):
        self.live = live

    def videos_by_id(self, ids):
        for vid in ids:
            if vid == "zzzzzzzzzzz":
                continue  # private or deleted
            yield {
                "youtube_video_id": vid,
                "title": f"Titolo {vid}",
                "description": "",
                "published_at": datetime.now(UTC),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "is_live": vid in self.live,
                "duration": "PT1M",
                "channel": {"id": "UCsingle", "name": "Canale", "playlist": "UUsingle"},
            }


def test_add_single_videos_queues_transcripts(factory, cfg):
    refs = [
        "https://youtu.be/abcdefghijk?si=x",
        "https://youtube.com/shorts/lmnopqrstuv",
        "zzzzzzzzzzz",
        "https://example.com/not-a-video",
        "https://youtu.be/liveliveliv",
    ]
    results = add_videos(factory, cfg, refs, SingleVideos(live={"liveliveliv"}))
    outcomes = {r["id"]: r["outcome"] for r in results}
    assert outcomes["abcdefghijk"] == outcomes["lmnopqrstuv"] == "aggiunto"
    assert outcomes["zzzzzzzzzzz"].startswith("non trovato")
    assert "Non è un link" in outcomes["https://example.com/not-a-video"]
    assert outcomes["liveliveliv"].startswith("diretta")  # not added
    assert all(r.get("document_id") for r in results if r["outcome"] == "aggiunto")
    again = add_videos(factory, cfg, refs[:1], SingleVideos())
    assert again[0]["outcome"] == "già presente"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Video)) == 2
        jobs = session.scalars(select(Job).where(Job.kind == "transcript")).all()
        assert len(jobs) == 2
        assert session.scalar(select(func.count()).select_from(Document)) == 2
        assert not session.scalars(select(Job).where(Job.kind == "whisper")).all()


def test_add_single_video_with_whisper(factory, cfg):
    off = add_videos(factory, cfg, ["abcdefghijk"], SingleVideos(), whisper=True)
    assert "Whisper non attivo" in off[0]["outcome"]
    cfg.config_file.write_text("whisper:\n  enabled: true\n", encoding="utf-8")
    first = add_videos(factory, cfg, ["abcdefghijk"], SingleVideos(), whisper=True)
    assert first[0]["outcome"] == "già presente, Whisper in coda"
    with factory() as session:  # asked by the user: no length limit, replaces captions
        assert session.scalar(select(Job).where(Job.kind == "whisper")).payload["manual"]
    second = add_videos(factory, cfg, ["abcdefghijk"], SingleVideos(), whisper=True)
    assert "Whisper in coda" in second[0]["outcome"]  # same job, not a second one
    with factory() as session:
        assert len(session.scalars(select(Job).where(Job.kind == "whisper")).all()) == 1


def test_retried_whisper_job_runs_again_on_a_transcribed_video(factory, cfg):
    from knowledge_rag.jobs import retry_job

    cfg.config_file.write_text("whisper:\n  enabled: true\n", encoding="utf-8")
    add_videos(factory, cfg, ["abcdefghijk"], SingleVideos(), whisper=True)

    class Whisper:
        def __init__(self, text):
            self.text = text

        def fetch(self, *args):
            return {
                "segments": [{"text": self.text, "start": 0, "duration": 2}],
                "metadata": {"language": "it", "track_type": "whisper"},
            }

    with factory() as session:
        video = session.scalar(select(Video))
        job = session.scalar(select(Job).where(Job.kind == "whisper"))
        video_id, job_id = str(video.id), job.id
    acquire_transcript(factory, cfg, video_id, Whisper("Cloud Code."), source="whisper")
    with factory.begin() as session:
        job = session.get(Job, job_id)
        job.state = "done"
    with factory.begin() as session:
        retry_job(session, job_id)
    with factory() as session:
        assert session.get(Job, job_id).payload["manual"] is True
    acquire_transcript(
        factory, cfg, video_id, Whisper("Claude Code."), source="whisper", manual=True
    )
    with factory() as session:
        document = session.scalar(select(Document))
        from knowledge_rag.models import Version

        assert session.get(Version, document.active_version_id).corrected_text == "Claude Code."


def test_skipped_whisper_job_says_why(factory, cfg):
    add_videos(factory, cfg, ["abcdefghijk"], SingleVideos())

    class TooLong:
        def fetch(self, *args):
            raise TranscriptUnavailable("whisper_skipped", "video troppo lungo")

    with factory() as session:
        video_id = str(session.scalar(select(Video)).id)
    note = acquire_transcript(factory, cfg, video_id, TooLong(), source="whisper")
    assert note == "Whisper non eseguito: video troppo lungo"


def test_caption_text_split_into_paragraphs():
    sentence = "Questa è una frase dei sottotitoli abbastanza lunga da contare. "
    text = (sentence * 40).strip()
    result = paragraphs(text, size=300)
    parts = result.split("\n\n")
    assert len(parts) > 5 and all(len(p) <= 300 for p in parts)
    assert " ".join(parts) == text  # nothing lost or changed
    assert paragraphs("Riga uno.\nRiga due.") == "Riga uno.\nRiga due."  # already formatted


class MetadataFixture:
    def resolve_channel(self, ref):
        return {"id": "UCfixture", "name": "Fixture", "playlist": "UUfixture"}

    def videos(self, *args, **kwargs):
        for vid in ("abcdefghijk", "lmnopqrstuv"):
            yield {
                "youtube_video_id": vid,
                "title": vid,
                "description": "",
                "published_at": datetime.now(UTC),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "is_live": False,
                "duration": "PT1M",
            }


def test_sync_and_missing_transcript_do_not_block_other_video(factory, cfg):
    cfg.config_file.write_text('channels:\n  - reference: "@fixture"\n', encoding="utf-8")
    sync_channels(factory, cfg, MetadataFixture())
    sync_channels(factory, cfg, MetadataFixture())
    with factory() as session:
        videos = session.scalars(select(Video).order_by(Video.youtube_video_id)).all()
        assert len(videos) == session.scalar(select(func.count()).select_from(Job)) == 2

    class Missing:
        def fetch(self, *args):
            raise TranscriptUnavailable("no_transcript", "No transcript")

    class Available:
        def fetch(self, *args):
            return {
                "segments": [{"text": "Qdrant indicizza dati.", "start": 4, "duration": 2}],
                "metadata": {"language": "it", "provider": "fixture"},
            }

    acquire_transcript(factory, cfg, str(videos[0].id), Missing())
    acquire_transcript(factory, cfg, str(videos[1].id), Available())
    with factory() as session:
        assert session.get(Video, videos[0].id).acquisition_status == "no_transcript"
        assert session.get(Video, videos[1].id).acquisition_status == "ready"
        assert session.scalar(
            select(Document).where(Document.video_id == videos[1].id)
        ).active_version_id


def test_pagination_finds_all_videos():
    calls = []

    def handle(request):
        calls.append(request)
        if request.url.path.endswith("playlistItems"):
            page = request.url.params.get("pageToken")
            vid = "second" if page else "first"
            result = {"items": [{"contentDetails": {"videoId": vid}}]}
            if not page:
                result["nextPageToken"] = "page2"
        else:
            vid = request.url.params["id"]
            result = {
                "items": [
                    {
                        "id": vid,
                        "snippet": {"title": vid, "publishedAt": datetime.now(UTC).isoformat()},
                    }
                ]
            }
        return httpx.Response(200, json=result)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        adapter = YouTubeMetadata("test-key", client)
        result = list(adapter.videos("playlist", initial=False, max_initial=1))
    assert [item["youtube_video_id"] for item in result] == ["first", "second"]
    assert len(calls) == 4


def test_provider_budget_and_cache(factory, cfg):
    cfg = cfg.model_copy(
        update={
            "provider_api_key": __import__("pydantic").SecretStr("dummy"),
            "max_paid_calls_per_day": 1,
        }
    )
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Test [1]"}}], "usage": {"total_tokens": 12}},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        provider = Providers(cfg, factory, client)
        assert provider.paid("chat", "fixture-model", {"messages": []})
        assert provider.paid("chat", "fixture-model", {"messages": []})
        with pytest.raises(BudgetExceeded):
            provider.paid("chat", "fixture-model", {"messages": ["different"]})
    assert len(requests) == 1
