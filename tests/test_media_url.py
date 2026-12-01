import socket

import pytest

from app.services.media_url import (
    MediaLinkError,
    download_public_video,
    extract_youtube_video_id,
)
from app.services.subtitles import parse_subtitles


def test_extract_youtube_video_id_supports_watch_and_short_links():
    assert (
        extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        == "dQw4w9WgXcQ"
    )
    assert (
        extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ?t=30")
        == "dQw4w9WgXcQ"
    )


def test_extract_youtube_video_id_rejects_lookalike_hosts():
    assert extract_youtube_video_id(
        "https://youtube.com.example.org/watch?v=dQw4w9WgXcQ"
    ) is None


def test_direct_video_download_rejects_non_https_and_private_addresses(tmp_path):
    with pytest.raises(MediaLinkError, match="HTTPS"):
        download_public_video("http://media.example/lecture.mp4", tmp_path)

    with pytest.raises(MediaLinkError, match="public address"):
        download_public_video("https://127.0.0.1/lecture.mp4", tmp_path)


def test_direct_video_download_revalidates_redirect_targets(tmp_path, monkeypatch):
    import app.services.media_url as media_url

    real_resolve = media_url._resolve_public_addresses

    def resolve(host, port):
        if host == "media.example":
            return [(socket.AF_INET, ("93.184.216.34", port))]
        return real_resolve(host, port)

    class RedirectResponse:
        status = 302

        @staticmethod
        def getheader(name):
            return "https://127.0.0.1/private.mp4" if name == "Location" else None

    class RedirectConnection:
        requests = 0

        def __init__(self, host, addresses, timeout):
            pass

        def request(self, method, path, headers):
            type(self).requests += 1

        @staticmethod
        def getresponse():
            return RedirectResponse()

        @staticmethod
        def close():
            pass

    monkeypatch.setattr(media_url, "_resolve_public_addresses", resolve)
    monkeypatch.setattr(
        media_url,
        "_PinnedHTTPSConnection",
        RedirectConnection,
    )

    with pytest.raises(MediaLinkError, match="public address"):
        download_public_video("https://media.example/lecture.mp4", tmp_path)

    assert RedirectConnection.requests == 1


def test_direct_video_download_checks_content_and_writes_media(tmp_path, monkeypatch):
    import app.services.media_url as media_url

    class VideoResponse:
        status = 200

        def __init__(self, content_type, body):
            self.headers = {
                "Content-Type": content_type,
                "Content-Length": str(len(body)),
            }
            self.body = body

        def getheader(self, name, default=None):
            return self.headers.get(name, default)

        def read(self, size):
            chunk, self.body = self.body[:size], self.body[size:]
            return chunk

    class VideoConnection:
        response = None

        def __init__(self, host, addresses, timeout):
            pass

        @staticmethod
        def request(method, path, headers):
            pass

        @classmethod
        def getresponse(cls):
            return cls.response

        @staticmethod
        def close():
            pass

    monkeypatch.setattr(
        media_url,
        "_resolve_public_addresses",
        lambda host, port: [(socket.AF_INET, ("93.184.216.34", port))],
    )
    monkeypatch.setattr(media_url, "_PinnedHTTPSConnection", VideoConnection)
    VideoConnection.response = VideoResponse(
        "video/mp4",
        b"\x00\x00\x00\x18ftypisom",
    )

    video_path = download_public_video(
        "https://media.example/lecture.mp4",
        tmp_path,
    )

    assert video_path.name == "lecture.mp4"
    assert video_path.read_bytes() == b"\x00\x00\x00\x18ftypisom"

    VideoConnection.response = VideoResponse("text/html", b"<html>not video</html>")
    with pytest.raises(MediaLinkError, match="directly"):
        download_public_video("https://media.example/page", tmp_path)


def test_parse_vtt_and_srt_captions_into_timestamped_segments():
    vtt = (
        "WEBVTT\n\n"
        "00:00:01.250 --> 00:00:03.000 align:start\n"
        "<v Lecturer>Hello &amp; welcome</v>\n"
    ).encode()
    srt = b"1\n00:00:04,000 --> 00:00:05,500\nNext idea\n"

    assert parse_subtitles("captions.vtt", vtt) == [
        {"start": 1.25, "end": 3.0, "text": "Hello & welcome"}
    ]
    assert parse_subtitles("captions.srt", srt) == [
        {"start": 4.0, "end": 5.5, "text": "Next idea"}
    ]


def test_parse_subtitles_rejects_files_without_caption_cues():
    with pytest.raises(ValueError, match="No subtitle captions"):
        parse_subtitles("empty.vtt", b"WEBVTT\n\n")
