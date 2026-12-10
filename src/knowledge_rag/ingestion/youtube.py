import re
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import parse_qs, urlparse

import httpx
from youtube_transcript_api import (
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def parse_video_id(reference):
    """The 11-character id from a video id or a YouTube URL (watch, youtu.be, shorts, live)."""
    reference = reference.strip()
    if VIDEO_ID.fullmatch(reference):
        return reference
    url = urlparse(reference if "://" in reference else "https://" + reference)
    host = (url.hostname or "").removeprefix("www.").removeprefix("m.")
    candidate = None
    if host == "youtu.be":
        candidate = url.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com"):
        parts = url.path.strip("/").split("/")
        if parts[0] == "watch":
            candidate = (parse_qs(url.query).get("v") or [None])[0]
        elif len(parts) > 1 and parts[0] in ("shorts", "live", "embed", "v"):
            candidate = parts[1]
    if candidate and VIDEO_ID.fullmatch(candidate):
        return candidate
    raise ValueError(f"Non è un link a un video YouTube: {reference}")


def _video_data(item):
    snippet = item["snippet"]
    return {
        "youtube_video_id": item["id"],
        "title": snippet["title"],
        "description": snippet.get("description", ""),
        "published_at": datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00")),
        "url": f"https://www.youtube.com/watch?v={item['id']}",
        "is_live": snippet.get("liveBroadcastContent") in ("live", "upcoming"),
        "duration": item.get("contentDetails", {}).get("duration", ""),
    }


class TranscriptUnavailable(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class TranscriptProvider(Protocol):
    def fetch(self, video_id: str, languages: list[str]) -> dict: ...


class YouTubeTranscripts:
    def fetch(self, video_id, languages):
        try:
            tracks = list(YouTubeTranscriptApi().list(video_id))
            # Prefer configured language order; manual track wins within a language.
            preferred = sorted(
                tracks,
                key=lambda t: (
                    languages.index(t.language_code)
                    if t.language_code in languages
                    else len(languages),
                    t.is_generated,
                ),
            )
            if not preferred:
                raise TranscriptUnavailable("no_transcript", "No available transcript track")
            track = preferred[0]
            fetched = track.fetch()
            return {
                "segments": fetched.to_raw_data(),
                "metadata": {
                    "language": track.language_code,
                    "track_type": "auto" if track.is_generated else "manual",
                    "provider": "youtube-transcript-api",
                },
            }
        except TranscriptsDisabled as exc:
            raise TranscriptUnavailable("disabled", "Subtitles disabled") from exc
        except NoTranscriptFound as exc:
            raise TranscriptUnavailable("no_transcript", "No available transcript") from exc
        except RequestBlocked as exc:
            raise TranscriptUnavailable("blocked", "YouTube blocked this IP/request") from exc
        except VideoUnavailable as exc:
            raise TranscriptUnavailable("unavailable", "Video unavailable") from exc


class YouTubeMetadata:
    def __init__(self, api_key, client=None):
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=30)

    def close(self):
        self.client.close()

    def get(self, resource, **params):
        if not self.api_key:
            raise ValueError("YOUTUBE_API_KEY required for live channel synchronization")
        response = self.client.get(
            f"https://www.googleapis.com/youtube/v3/{resource}",
            params={"key": self.api_key, **params},
        )
        if response.status_code >= 400:
            # Never include the request URL because it contains the API key.
            raise RuntimeError(f"YouTube Data API HTTP {response.status_code}")
        return response.json()

    def resolve_channel(self, reference):
        if reference.startswith("UC"):
            selector = {"id": reference}
        elif reference.startswith("@"):
            selector = {"forHandle": reference}
        else:
            raise ValueError("Configure a UC... channel ID or @handle")
        items = self.get("channels", part="snippet,contentDetails", **selector).get("items", [])
        if not items:
            raise ValueError("Channel not found")
        item = items[0]
        return {
            "id": item["id"],
            "name": item["snippet"]["title"],
            "playlist": item["contentDetails"]["relatedPlaylists"]["uploads"],
        }

    def videos_by_id(self, ids):
        """Single videos with their channel (id, name, uploads playlist); unknown ids skipped."""
        for start in range(0, len(ids), 50):
            items = self.get(
                "videos", part="snippet,contentDetails", id=",".join(ids[start : start + 50])
            ).get("items", [])
            for item in items:
                data = _video_data(item)
                channel = item["snippet"]["channelId"]
                data["channel"] = {
                    "id": channel,
                    "name": item["snippet"].get("channelTitle", channel),
                    # The uploads playlist of a channel UCxxx is UUxxx.
                    "playlist": "UU" + channel[2:] if channel.startswith("UC") else None,
                }
                yield data

    def videos(self, playlist_id, days=30, max_initial=10, initial=False):
        cutoff = datetime.now(UTC) - timedelta(days=days)
        token, count = None, 0
        while True:
            params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}
            if token:
                params["pageToken"] = token
            page = self.get("playlistItems", **params)
            ids = [item["contentDetails"]["videoId"] for item in page.get("items", [])]
            if not ids:
                return
            items = self.get(
                "videos", part="snippet,contentDetails,liveStreamingDetails", id=",".join(ids)
            ).get("items", [])
            order = {vid: i for i, vid in enumerate(ids)}
            items.sort(key=lambda item: order[item["id"]])
            older = False
            for item in items:
                data = _video_data(item)
                if data["published_at"] < cutoff:
                    older = True
                    continue
                yield data
                count += 1
                if initial and max_initial and count >= max_initial:
                    return
            token = page.get("nextPageToken")
            if not token or older:
                return
