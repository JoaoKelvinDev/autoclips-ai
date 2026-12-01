from __future__ import annotations

import pytest

from app.media import storage
from app.media.errors import SourceError
from app.media.probe import parse_ffprobe, sniff_container
from app.media.url_safety import host_matches, validate_public_url
from app.services.projects import sanitize_filename


def public(_host: str) -> list[str]:
    return ["93.184.216.34"]


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/video.mp4",
        "http://127.0.0.1/video.mp4",
        "http://10.0.0.5/a.mp4",
        "http://192.168.0.10/a.mp4",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/a.mp4",
        "http://[::ffff:127.0.0.1]/a.mp4",
        "http://0.0.0.0/a.mp4",
        "http://servidor.local/a.mp4",
        "https://example.com:8080/a.mp4",
    ],
)
def test_blocks_internal_destinations(url: str) -> None:
    with pytest.raises(SourceError) as exc:
        validate_public_url(url, resolver=public)
    assert exc.value.code == "blocked_destination"


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://x.com/a.mp4", "javascript:alert(1)"])
def test_blocks_other_schemes(url: str) -> None:
    with pytest.raises(SourceError) as exc:
        validate_public_url(url, resolver=public)
    assert exc.value.code == "unsupported_scheme"


def test_blocks_dns_pointing_to_private_ip() -> None:
    with pytest.raises(SourceError) as exc:
        validate_public_url(
            "https://rebind.example.com/a.mp4", resolver=lambda h: ["93.184.216.34", "10.1.2.3"]
        )
    assert exc.value.code == "blocked_destination"


def test_accepts_public_url_and_rejects_credentials() -> None:
    assert validate_public_url("https://example.com/a.mp4", resolver=public) == "https://example.com/a.mp4"
    with pytest.raises(SourceError):
        validate_public_url("https://user:pass@example.com/a.mp4", resolver=public)


def test_host_matches_subdomains_only() -> None:
    assert host_matches("https://www.youtube.com/watch?v=x", ["youtube.com"])
    assert host_matches("https://youtu.be/x", ["youtu.be"])
    assert not host_matches("https://notyoutube.com/x", ["youtube.com"])
    assert not host_matches("https://youtube.com.evil.com/x", ["youtube.com"])


def test_sniff_container() -> None:
    assert sniff_container(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8) == "mp4"
    assert sniff_container(b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 8) == "mov"
    assert sniff_container(b"\x1a\x45\xdf\xa3" + b"\x00" * 20 + b"webm") == "webm"
    assert sniff_container(b"\x1a\x45\xdf\xa3" + b"\x00" * 30) == "mkv"
    assert sniff_container(b"<html><body>") is None


def test_parse_ffprobe_rotation_and_attached_picture() -> None:
    data = {
        "format": {"duration": "12.5", "format_name": "mov,mp4", "bit_rate": "1000"},
        "streams": [
            {"codec_type": "video", "codec_name": "mjpeg", "disposition": {"attached_pic": 1}},
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
                "side_data_list": [{"rotation": -90}],
            },
        ],
    }
    info = parse_ffprobe(data)
    assert (info.width, info.height) == (1080, 1920)  # vídeo gravado em pé
    assert info.fps == 29.97 and info.video_codec == "h264"
    assert info.has_audio is False and info.audio_codec is None
    assert info.duration_seconds == 12.5


def test_parse_ffprobe_without_video_fails() -> None:
    with pytest.raises(SourceError) as exc:
        parse_ffprobe({"streams": [{"codec_type": "audio"}], "format": {}})
    assert exc.value.code == "no_video_stream"


def test_sanitize_filename_and_storage_traversal() -> None:
    assert sanitize_filename("..\\..\\Windows\\evil.mp4") == "evil.mp4"
    assert sanitize_filename("C:/x/meu\x00video.mp4") == "meuvideo.mp4"
    with pytest.raises(storage.StorageError):
        storage.project_dir("../../etc")
    with pytest.raises(storage.StorageError):
        storage.resolve_key("../../fora.txt")
