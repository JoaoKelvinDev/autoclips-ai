from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PostView(BaseModel):
    id: str
    kind: str = "clip"  # clip | studio
    clip_id: str | None = None
    animation_id: str | None = None
    project_id: str
    project_title: str
    clip_title: str
    clip_rank: int | None = None
    duration_seconds: float | None = None
    platform: str
    scheduled_at: datetime
    local_time: str
    local_label: str
    caption: str
    hashtags: list[str]
    full_caption: str
    status: str
    status_label: str
    mode: str
    delivery: str = "auto"
    delivery_label: str = ""
    post_options: dict = Field(default_factory=dict)
    post_url: str | None = None
    send_via: str | None = None  # buffer | direct | draft
    buffer_channel: str | None = None  # canal do Buffer que publica por esta conta
    attempts: int
    last_error: str | None = None
    due_at: datetime | None = None
    done_at: datetime | None = None
    video_url: str
    cover_url: str | None = None
    download_url: str
    account_id: str | None = None
    account_name: str | None = None
    account_missing: bool = False
    account_kind: str = "tiktok"  # tiktok | kwai | youtube
    youtube_title: str | None = None  # YouTube: título do Short (a legenda vira a descrição)
    platform_label: str = "TikTok"
    kwai_title: str | None = None  # Kwai: título de até 30 caracteres
    kwai_text: str | None = None  # Kwai: legenda + hashtags, até 1000 caracteres


class PostList(BaseModel):
    items: list[PostView]
    due_count: int
    due_kwai: int = 0
    pending_count: int = 0  # Fase A-1: vídeos esperando o “Aprovar”
    connected: bool
    next_slots: list[str]


class ScheduleRequest(BaseModel):
    clip_id: str
    scheduled_at: datetime | None = None  # sem fuso = horário local do usuário; vazio = próximo livre
    caption: str | None = Field(default=None, max_length=2200)
    hashtags: list[str] | None = Field(default=None, max_length=30)
    account_id: str | None = None  # vazio = conta padrão


class ScheduleAnimationRequest(BaseModel):
    scheduled_at: datetime | None = None
    caption: str | None = Field(default=None, max_length=2200)
    hashtags: list[str] | None = None
    account_id: str | None = None


class ScheduleProjectRequest(BaseModel):
    clip_ids: list[str] | None = None
    account_id: str | None = None


class PostOptions(BaseModel):
    privacy_level: str | None = None
    allow_comment: bool | None = None
    allow_duet: bool | None = None
    allow_stitch: bool | None = None
    brand_content: bool | None = None
    brand_organic: bool | None = None
    ai_generated: bool | None = None  # aviso “feito com IA” (pelo Buffer)


class Approve(BaseModel):
    """Fase A-2: privacidade e interações escolhidas no “Aprovar” (post direto após a auditoria)."""

    options: PostOptions | None = None


class ApproveMany(Approve):
    ids: list[str] = Field(max_length=500)


class PostUpdate(BaseModel):
    scheduled_at: datetime | None = None
    caption: str | None = Field(default=None, max_length=2200)
    hashtags: list[str] | None = Field(default=None, max_length=30)
    delivery: str | None = None
    options: PostOptions | None = None
    account_id: str | None = None
    title: str | None = Field(default=None, max_length=100)  # só no YouTube


class PublishingSettings(BaseModel):
    timezone: str
    windows: dict[str, list[str]]
    max_per_day: int
    min_gap_minutes: int
    default_hashtags: list[str]
    post_defaults: dict | None = None
    auto_schedule: dict[str, bool] | None = None  # {"clips": bool, "studio": bool}
    auto_accounts: list[str] | None = None  # contas do automático (vazio = só a padrão)
    require_approval: bool | None = None  # Fase A-1: o automático espera o “Aprovar”


class PublishingSettingsView(PublishingSettings):
    weekdays: list[str]
    defaults: dict


class TikTokAccount(BaseModel):
    configured: bool
    connected: bool
    display_name: str | None = None
    avatar_url: str | None = None
    connected_at: str | None = None
    scopes: list[str]
    missing_scopes: list[str]
    mode: str
    audited: bool = False
    redirect_uri: str
    last_error: str | None = None
    id: str | None = None
    accounts: list[dict] = []


class TikTokConnect(BaseModel):
    url: str


class TikTokCreator(BaseModel):
    """Opções da conta para o post direto (o TikTok exige mostrar isso antes de postar)."""

    nickname: str | None = None
    username: str | None = None
    avatar_url: str | None = None
    privacy_options: list[str]
    privacy_labels: dict[str, str]
    comment_disabled: bool = False
    duet_disabled: bool = False
    stitch_disabled: bool = False
    max_duration_seconds: int | None = None
    audited: bool = False


class BufferChannel(BaseModel):
    id: str
    name: str
    display_name: str = ""
    disconnected: bool = False
    locked: bool = False
    paused: bool = False


class BufferAccount(BaseModel):
    """Conta do TikTok no AutoClips e o canal do Buffer que publica por ela."""

    id: str
    name: str
    channel_id: str | None = None


class BufferOwnAccount(BaseModel):
    """Canal do Buffer sem login do TikTok no AutoClips: publica só por lá."""

    id: str
    name: str


class BufferView(BaseModel):
    configured: bool  # há chave no .env
    connected: bool  # a chave funcionou
    enabled: bool
    active: bool
    organization: str | None = None
    limit: int
    channels: list[BufferChannel]
    accounts: list[BufferAccount]
    own_accounts: list[BufferOwnAccount] = []
    checked_at: str | None = None
    last_error: str | None = None


class BufferUpdate(BaseModel):
    enabled: bool | None = None
    channel_map: dict[str, str] | None = None  # conta do TikTok → canal do Buffer


class KwaiProfile(BaseModel):
    id: str
    name: str


class KwaiConfig(BaseModel):
    profiles: list[KwaiProfile]
    mirror: bool  # todo post novo do TikTok ganha o gêmeo no Kwai


class KwaiConfigUpdate(BaseModel):
    names: list[str] = Field(default_factory=list, max_length=10)
    mirror: bool = True


class KwaiTwinRequest(BaseModel):
    profile_id: str | None = None  # vazio = o primeiro perfil


class ScheduleYouTubeRequest(BaseModel):
    scheduled_at: datetime | None = None  # sem fuso = horário local do usuário; vazio = próximo livre
    title: str | None = Field(default=None, max_length=100)
    caption: str | None = Field(default=None, max_length=2200)
    hashtags: list[str] | None = Field(default=None, max_length=30)


class YouTubeSettings(BaseModel):
    windows: dict[str, list[str]]
    max_per_day: int = Field(ge=1, le=10)


class ShareLink(BaseModel):
    url: str  # página do post para abrir no celular
    lan: bool  # o endereço usa o IP da rede local (o celular alcança se a API ouvir na rede)
    qr_url: str | None = None  # QR code em SVG (só com a biblioteca opcional "segno" instalada)
