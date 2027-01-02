"""Isola os testes: banco SQLite e storage em diretório temporário."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="autoclips-test-"))
os.environ["APP_ENV"] = "test"
os.environ["JOB_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = str(_tmp / "storage")
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["TREND_AUTO_REFRESH_ENABLED"] = "false"
# Os testes usam os padrões do projeto, mesmo que o .env local ligue o download por link.
os.environ["SOURCE_YTDLP_ENABLED"] = "false"
os.environ["MOBILE_TUNNEL_ENABLED"] = "false"  # o túnel Cloudflare do .env não sobe nos testes
# ...e nunca chamam a IA de verdade, mesmo com a chave do Gemini no .env.
os.environ["SCRIPT_PROVIDER"] = "template"
os.environ["SCORING_PROVIDER"] = "heuristic"
os.environ["GEMINI_API_KEY"] = ""
os.environ["BUFFER_API_KEY"] = ""  # nem publicam nada pelo Buffer
os.environ["YOUTUBE_CLIENT_ID"] = ""  # nem pelo YouTube
os.environ["YOUTUBE_CLIENT_SECRET"] = ""

import shutil  # noqa: E402
import subprocess  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _never_call_real_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante que nenhum teste chame APIs externas reais."""
    from app.services.trends import service

    def _blocked(platform: str):  # noqa: ANN202
        raise AssertionError(f"Teste tentou usar o conector real de {platform}")

    monkeypatch.setattr(service, "provider_factory", _blocked)


@pytest.fixture(autouse=True)
def _never_call_real_news(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.news import service

    def _blocked():  # noqa: ANN202
        raise AssertionError("Teste tentou usar um conector real de notícias")

    monkeypatch.setattr(service, "rss_provider_factory", _blocked)
    monkeypatch.setattr(service, "gdelt_provider_factory", _blocked)


@pytest.fixture(autouse=True)
def _never_draw_real_scenery(monkeypatch: pytest.MonkeyPatch) -> None:
    """O desenho dos cenários (job em segundo plano) nunca chama a IA de verdade nos testes."""
    from app.services.studio import scenery
    from app.studio_art.scenery import SceneryError

    def _blocked(name: str, description: str, **_kw: object) -> str:
        raise SceneryError("desenho desligado nos testes")

    monkeypatch.setattr(scenery, "draw_place", _blocked)


@pytest.fixture(autouse=True)
def _never_open_real_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    """O robô do Google Flow nunca abre o navegador (nem gasta créditos) nos testes."""
    from app.services.studio import flow_robot

    def _blocked() -> int:
        raise AssertionError("Teste tentou abrir o Google Flow de verdade")

    monkeypatch.setattr(flow_robot, "_launch", _blocked)


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não instalado")
    out = tmp_path_factory.mktemp("media") / "amostra.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=16000",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(out),
        ],
        check=True,
        timeout=60,
    )
    return out


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    """Aplica as migrações antes de qualquer teste (independe da ordem dos arquivos)."""
    from app.core.database import init_db

    init_db()
