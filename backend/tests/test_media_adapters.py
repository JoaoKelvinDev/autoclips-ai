from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.media.adapters import DirectMediaSourceAdapter, DownloadContext, YtDlpSourceAdapter
from app.media.errors import CancelledError, SourceError

MP4_HEAD = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 52


def public(_host: str) -> list[str]:
    return ["93.184.216.34"]


def direct(handler) -> DirectMediaSourceAdapter:  # noqa: ANN001
    return DirectMediaSourceAdapter(transport=httpx.MockTransport(handler), resolver=public)


def test_direct_download_ok(tmp_path: Path) -> None:
    body = MP4_HEAD + b"x" * 5000
    progress: list[float | None] = []

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"Content-Type": "video/mp4"})

    path = direct(handler).download(
        "https://cdn.example.com/v.mp4", tmp_path, DownloadContext(on_progress=progress.append)
    )
    assert path.name == "original.mp4" and path.read_bytes() == body
    assert progress and progress[-1] == 100.0
    assert not (tmp_path / "download.part").exists()


def test_direct_redirect_to_internal_is_blocked(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin.mp4"})

    with pytest.raises(SourceError) as exc:
        direct(handler).download("https://cdn.example.com/v.mp4", tmp_path, DownloadContext())
    assert exc.value.code == "blocked_destination"


def test_direct_rejects_html_and_fake_video(tmp_path: Path) -> None:
    html = direct(lambda r: httpx.Response(200, content=b"<html>", headers={"Content-Type": "text/html"}))
    with pytest.raises(SourceError) as exc:
        html.download("https://x.example.com/v.mp4", tmp_path, DownloadContext())
    assert exc.value.code == "not_a_video"

    fake = direct(
        lambda r: httpx.Response(200, content=b"nao sou video" * 10, headers={"Content-Type": "video/mp4"})
    )
    with pytest.raises(SourceError) as exc:
        fake.download("https://x.example.com/v.mp4", tmp_path, DownloadContext())
    assert exc.value.code == "not_a_video"
    assert list(tmp_path.iterdir()) == []


def test_direct_size_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 1)
    big = direct(
        lambda r: httpx.Response(
            200, headers={"Content-Type": "video/mp4", "Content-Length": str(5 * 1024 * 1024)}
        )
    )
    with pytest.raises(SourceError) as exc:
        big.download("https://x.example.com/v.mp4", tmp_path, DownloadContext())
    assert exc.value.code == "too_large"


def test_direct_cancel_mid_download(tmp_path: Path) -> None:
    body = MP4_HEAD + b"x" * (3 * 1024 * 1024)
    adapter = direct(lambda r: httpx.Response(200, content=body, headers={"Content-Type": "video/mp4"}))
    with pytest.raises(CancelledError):
        adapter.download("https://x.example.com/v.mp4", tmp_path, DownloadContext(is_cancelled=lambda: True))
    assert not (tmp_path / "download.part").exists()


class FakeYDL:
    def __init__(self, opts: dict, info: dict) -> None:
        self.opts = opts
        self.info = info

    def __enter__(self):  # noqa: ANN204
        return self

    def __exit__(self, *a) -> None:  # noqa: ANN002
        return None

    def extract_info(self, url: str, download: bool = False) -> dict:
        return self.info

    def download(self, urls: list[str]) -> None:
        out = Path(self.opts["outtmpl"].replace("%(ext)s", "mp4"))
        out.write_bytes(MP4_HEAD)
        for hook in self.opts["progress_hooks"]:
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})


def test_ytdlp_disabled_by_default() -> None:
    adapter = YtDlpSourceAdapter(ydl_factory=lambda o: FakeYDL(o, {}))
    assert adapter.can_handle("https://www.youtube.com/watch?v=abc")
    with pytest.raises(SourceError) as exc:
        adapter.inspect("https://www.youtube.com/watch?v=abc")
    assert exc.value.code == "link_download_disabled" and exc.value.status_code == 409


def test_ytdlp_enabled_download_and_live_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "source_ytdlp_enabled", True)
    ok = YtDlpSourceAdapter(ydl_factory=lambda o: FakeYDL(o, {"title": "T", "duration": 30}))
    assert ok.inspect("https://youtu.be/abc").title == "T"
    seen: list[float | None] = []
    path = ok.download("https://youtu.be/abc", tmp_path, DownloadContext(on_progress=seen.append))
    assert path.name == "original.mp4" and seen == [50.0]

    opts_seen: list[dict] = []

    def factory(o: dict) -> FakeYDL:
        opts_seen.append(o)
        return FakeYDL(o, {"is_live": True})

    live = YtDlpSourceAdapter(ydl_factory=factory)
    with pytest.raises(SourceError) as exc:
        live.inspect("https://youtu.be/abc")
    assert exc.value.code == "live_not_supported"
    assert opts_seen[0]["cookiefile"] is None and opts_seen[0]["noplaylist"] is True
