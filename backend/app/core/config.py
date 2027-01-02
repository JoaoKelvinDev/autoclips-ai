"""Configuração central carregada de variáveis de ambiente (.env).

Todas as integrações pagas/externas ficam desligadas por padrão: o produto precisa
funcionar sem nenhuma chave de API.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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
    ffprobe_timeout_seconds: int = Field(default=120, ge=5)

    # --- Transcrição local (faster-whisper, gratuito) ----------------------------
    transcription_provider: Literal["faster_whisper"] = "faster_whisper"
    whisper_model: str = "small"  # tiny | base | small | medium | large-v3 (mais RAM e mais lento)
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = Field(default=4, ge=1, le=64)
    # Libera a RAM do modelo ao fim de cada transcrição (bom para notebooks com pouca memória).
    whisper_unload_after_job: bool = True
    transcription_language: str = "auto"

    # --- Render dos cortes (FFmpeg) -------------------------------------------------
    video_output_width: int = Field(default=1080, ge=240, le=3840)
    video_output_height: int = Field(default=1920, ge=240, le=3840)
    video_output_fps: int = Field(default=30, ge=15, le=60)
    video_output_crf: int = Field(default=22, ge=14, le=35)
    video_output_preset: Literal["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"] = (
        "medium"
    )
    # Threads do x264: limitar deixa o notebook usável durante o render (0 = automático).
    video_render_threads: int = Field(default=4, ge=0, le=64)
    video_render_timeout_seconds: int = Field(default=1800, ge=60)

    # --- Motor de Cortes: entrada de mídia ---------------------------------------
    # URL direta de arquivo de vídeo (https://.../video.mp4): ligado, com proteção contra SSRF.
    source_direct_url_enabled: bool = True
    # Links de plataformas via yt-dlp: DESLIGADO por padrão (termos de uso das plataformas).
    source_ytdlp_enabled: bool = False
    source_ytdlp_allowed_domains: list[str] = ["youtube.com", "youtu.be"]
    source_download_timeout_seconds: int = Field(default=1800, ge=30)
    # Lado maior do vídeo em pixels (3840 = 4K).
    source_max_dimension: int = Field(default=3840, ge=144)

    # --- Radar de Tendências ---------------------------------------------------
    # Chave gratuita (quota diária) do Google Cloud. Vazia = fonte YouTube "needs_credentials".
    youtube_data_api_key: SecretStr = SecretStr("")
    youtube_daily_quota_units: int = Field(default=10_000, ge=1)
    trend_default_region: str = "BR"
    trend_cache_ttl_minutes: int = Field(default=60, ge=1)
    trend_manual_refresh_cooldown_minutes: int = Field(default=5, ge=0)
    trend_refresh_interval_minutes: int = Field(default=120, ge=5)
    # Auto-atualização em background só para consultas baratas (gráfico Populares = 1 unidade).
    trend_auto_refresh_enabled: bool = True
    trend_max_results_per_source: int = Field(default=50, ge=1, le=50)
    trend_snapshot_retention_days: int = Field(default=30, ge=1)
    tiktok_discovery_enabled: bool = False
    instagram_graph_enabled: bool = False

    # --- Radar de Notícias -----------------------------------------------------
    # RSS público de veículos (padrão) + GDELT DOC API (opcional, limite de 1 req/5s).
    news_rss_enabled: bool = True
    news_gdelt_enabled: bool = True
    news_default_region: str = "BR"
    news_cache_ttl_minutes: int = Field(default=30, ge=1)
    news_refresh_interval_minutes: int = Field(default=60, ge=10)
    news_manual_refresh_cooldown_minutes: int = Field(default=3, ge=0)
    news_auto_refresh_enabled: bool = True
    news_max_articles_per_query: int = Field(default=100, ge=10, le=250)
    news_retention_days: int = Field(default=7, ge=1)

    # --- Studio IA ----------------------------------------------------------------
    animation_default_style: str = "cartoon_2d"
    animation_max_duration_seconds: int = Field(default=120, ge=15, le=300)
    animation_require_script_approval: bool = True
    animation_default_budget_usd: float = Field(default=0, ge=0)
    animation_max_budget_usd: float = Field(default=5, ge=0)
    # Roteiro: template local (padrão, grátis) ou gemini (opcional, usa GEMINI_API_KEY).
    script_provider: Literal["template", "gemini"] = "template"
    # Narração local e gratuita (Piper). A voz é baixada uma vez para storage/models/piper.
    piper_voice: str = "pt_BR-faber-medium"
    piper_voice_base_url: str = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
    piper_length_scale: float = Field(default=1.0, ge=0.5, le=2.0)  # >1 = fala mais devagar

    # Integrações pagas: desligadas por padrão (regra do projeto: gratuito por padrão).
    animation_allow_paid_generation: bool = False
    # Seleção de trechos: heurística local (padrão, grátis) ou Gemini (opcional, exige chave).
    # Com Gemini, trechos da transcrição são enviados ao Google; na camada gratuita os dados
    # podem ser usados para melhorar os produtos do Google.
    scoring_provider: Literal["heuristic", "gemini"] = "heuristic"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-flash-latest"
    # Reservas (vírgula) quando o modelo principal está sobrecarregado ou lento; tempo é por tentativa.
    gemini_fallback_models: str = "gemini-3.5-flash,gemini-flash-lite-latest,gemini-3.5-flash-lite"
    gemini_timeout_seconds: int = Field(default=45, ge=5)

    # Publicação no TikTok (Fase P-2). App Desktop do portal de desenvolvedores; o login volta para
    # o endereço abaixo (tem que estar cadastrado igual no Login Kit). Chaves só no .env.
    tiktok_client_key: str = ""
    tiktok_client_secret: SecretStr = SecretStr("")
    tiktok_redirect_uri: str = "http://127.0.0.1:8000/api/v1/publishing/tiktok/callback/"
    # Post direto (P-2B): pede o escopo video.publish no login (precisa do Direct Post ligado no portal).
    tiktok_direct_post: bool = True
    # Só depois que o TikTok aprovar o app na auditoria: libera posts públicos. Antes disso, só "Só eu".
    tiktok_app_audited: bool = False
    # Publicação automática pelo Buffer (buffer.com → Settings → API): o vídeo aprovado na Agenda sai público
    # no horário. A chave precisa de permissão para posts e arquivos. Vazio = não usa o Buffer.
    buffer_api_key: SecretStr = SecretStr("")
    # YouTube Shorts (Fase Y-1): credencial OAuth do Google Cloud, tipo "App para computador". Grátis.
    youtube_client_id: str = ""
    youtube_client_secret: SecretStr = SecretStr("")
    youtube_redirect_uri: str = "http://127.0.0.1:8000/api/v1/publishing/youtube/callback"
    # K-2: servidor só com a página do post (vídeo + legenda) para o celular abrir pelo Wi-Fi. Desligado por
    # padrão; ligado, ouve na rede local nesta porta (a API em si continua só neste PC).
    share_lan_enabled: bool = False
    share_lan_port: int = 8001
    # Fase M: túnel HTTPS grátis da Cloudflare só para as páginas do celular (QR de publicação). Precisa do
    # cloudflared instalado (winget install Cloudflare.cloudflared); vazio = procura no PATH e no Arquivos
    # de Programas.
    mobile_tunnel_enabled: bool = False
    cloudflared_path: str = ""

    log_level: str = "INFO"

    @field_validator("gemini_model", "whisper_model", mode="before")
    @classmethod
    def _empty_uses_default(cls, value: object, info) -> object:  # noqa: ANN001
        # Variável presente mas vazia no .env (ex.: GEMINI_MODEL=) usa o padrão.
        if isinstance(value, str) and not value.strip():
            return cls.model_fields[info.field_name].default
        return value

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
