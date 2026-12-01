"""Configuração central carregada de variáveis de ambiente (.env).

Todas as integrações pagas/externas ficam desligadas por padrão: o produto precisa
funcionar sem nenhuma chave de API.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"

    # SQLite é o padrão gratuito/local; PostgreSQL via DATABASE_URL no modo Docker.
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'storage' / 'autoclips.db').as_posix()}"

    # local = worker em thread dentro do processo da API (sem Redis).
    # celery = fila Celery + Redis (docker-compose).
    job_backend: Literal["local", "celery"] = "local"
    redis_url: str = "redis://localhost:6379/0"

    storage_mode: Literal["local"] = "local"
    local_storage_path: Path = PROJECT_ROOT / "storage"
    max_upload_size_mb: int = Field(default=2048, ge=1)
    max_source_duration_minutes: int = Field(default=240, ge=1)
    max_concurrent_jobs: int = Field(default=1, ge=1)

    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"

    # Integrações pagas: desligadas por padrão (regra do projeto: gratuito por padrão).
    animation_allow_paid_generation: bool = False
    scoring_provider: str = "heuristic"

    log_level: str = "INFO"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def storage_path(self) -> Path:
        path = Path(self.local_storage_path)
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
