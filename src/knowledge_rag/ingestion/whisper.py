"""Local transcription fallback: download a video's audio and transcribe it with faster-whisper.

Used only when YouTube captions are blocked or missing. It runs in the optional `transcriber`
service (GPU), which installs the `whisper` extra; the main worker never imports this module.
Audio files are temporary and deleted after transcription.
"""

import tempfile
from pathlib import Path

from knowledge_rag.ingestion.youtube import TranscriptUnavailable

_MODELS = {}
# yt-dlp errors meaning that YouTube blocks the audio downloads from this IP for a while.
# A plain 403 is not here: yt-dlp also gets it for expired or unsigned format URLs of one
# video, which must not pause every Whisper job (it is retried by its own job).
BLOCKED_DOWNLOAD_ERRORS = ("not a bot", "try again later", "http error 429", "too many requests")
# yt-dlp errors that a later attempt cannot fix (checked before LATER_DOWNLOAD_ERRORS:
# "Video unavailable. This video has been removed" is final).
PERMANENT_DOWNLOAD_ERRORS = (
    "private video",
    "this video is private",
    "has been removed",
    "has been terminated",  # the channel's account is gone
    "no longer available",
    "members-only",
    "join this channel",
    "confirm your age",
    "age-restricted",
)
# yt-dlp errors that may pass: a scheduled stream or premiere (its audio exists only after
# it airs), or a generic "unavailable" (geo or temporary problem). Checked again daily.
LATER_DOWNLOAD_ERRORS = (
    "will begin",
    "premieres in",
    "live event",
    "is upcoming",
    "video unavailable",
    "this video is not available",
)


def _is_live(info):
    return bool(info.get("is_live")) or info.get("live_status") in ("is_live", "is_upcoming")


def download_audio(video_url, directory, max_minutes):
    """Best audio-only stream (no video, no conversion); returns the file path."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    rejected = []  # why match_filter skipped the video: decides between retry and skip

    def match_filter(info, *, incomplete=False):
        # A live (or upcoming) video first: it has no duration yet, its recording comes later.
        reason = (
            "live"
            if _is_live(info)
            else ("too long" if (info.get("duration") or 0) > max_minutes * 60 else None)
        )
        if reason:
            rejected.append(reason)
        return reason

    options = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": str(Path(directory) / "audio.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        # Skip live and very long videos (e.g. live replays) before downloading anything.
        "match_filter": match_filter,
    }
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(video_url, download=True)
    except DownloadError as exc:
        message = str(exc).casefold()
        # Checked first: "Video unavailable ... try again later" is a rate limit, not a removal.
        if any(text in message for text in BLOCKED_DOWNLOAD_ERRORS):
            status = "whisper_blocked"
        elif any(text in message for text in PERMANENT_DOWNLOAD_ERRORS):
            status = "whisper_skipped"
        elif any(text in message for text in LATER_DOWNLOAD_ERRORS):
            status = "whisper_later"
        else:
            status = "whisper_error"
        raise TranscriptUnavailable(status, f"Audio non scaricato: {exc}"[:500]) from exc
    files = sorted(Path(directory).glob("audio.*"))
    if not files:
        if "too long" in rejected:
            raise TranscriptUnavailable("whisper_skipped", "video troppo lungo")
        if "live" in rejected or (info and _is_live(info)):
            # Checked again a day later: the recording comes after the stream.
            raise TranscriptUnavailable(
                "whisper_later", "video in diretta: audio non ancora finale"
            )
        # No file and no known reason: this video only, checked again later.
        raise TranscriptUnavailable("whisper_later", "audio non scaricato, motivo sconosciuto")
    return files[0]


def load_model(name, device, compute_type):
    key = (name, device, compute_type)
    if key not in _MODELS:
        from faster_whisper import WhisperModel

        # Only one model in GPU memory: a changed whisper.model replaces the previous one.
        _MODELS.clear()
        _MODELS[key] = WhisperModel(name, device=device, compute_type=compute_type)
    return _MODELS[key]


class WhisperTranscripts:
    """Same contract as YouTubeTranscripts.fetch: {"segments": [...], "metadata": {...}}."""

    def __init__(self, settings):
        self.settings = settings

    def fetch(self, video_url, languages=None):
        spec = self.settings
        # Model first: a configuration error (no GPU, wrong model) must fail without
        # downloading the audio from YouTube at every attempt.
        model = load_model(spec["model"], spec["device"], spec["compute_type"])
        with tempfile.TemporaryDirectory(prefix="whisper-") as directory:
            audio = download_audio(video_url, directory, spec["max_minutes"])
            # vad_filter skips music/silence, which otherwise produces invented text.
            parts, info = model.transcribe(
                str(audio),
                vad_filter=True,
                beam_size=5,
                # Names spelled right ("Claude Code", not "Cloud Code"); only as context.
                initial_prompt=spec.get("vocabulary") or None,
            )
            segments = [
                {
                    "text": part.text.strip(),
                    "start": round(part.start, 2),
                    "duration": round(part.end - part.start, 2),
                }
                for part in parts
                if part.text.strip()
            ]
        if not segments:
            # Music only or silence: transcribing the same audio again gives the same result.
            raise TranscriptUnavailable("whisper_skipped", "Nessun parlato riconosciuto")
        return {
            "segments": segments,
            "metadata": {
                "language": info.language,
                "track_type": "whisper",
                "provider": f"faster-whisper:{spec['model']}",
                "audio_seconds": round(info.duration),
            },
        }
