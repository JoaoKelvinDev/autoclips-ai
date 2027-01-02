"""Agenda de publicação dos cortes no TikTok (Fase P-1).

* **Horários de engajamento:** faixas por dia da semana no fuso do usuário (padrão: Brasília), com
  um teto de posts por dia e um intervalo mínimo entre eles. Os padrões são uma referência inicial
  para o público brasileiro e podem ser editados; a P-3 aprende com os resultados dos próprios posts.
* **Fila:** cada corte já gerado (com vídeo) pode ser agendado num horário escolhido ou no próximo
  horário livre. “Agendar todos” distribui os cortes de um projeto pelos próximos horários bons.
* **Na hora marcada** o agendador (``scheduler.py``) marca o post como “hora de postar”; com o TikTok
  conectado (P-2) ele envia sozinho.
* **Studio IA e automático:** vídeos do Studio também entram na agenda. Com ``auto_schedule`` ligado
  (padrão), cada corte e cada vídeo do Studio que fica pronto entra sozinho no próximo horário livre,
  uma vez só (se o usuário tirar da agenda, não volta sozinho), desde que o TikTok esteja conectado.
* **Post direto (P-2B):** com o escopo ``video.publish`` o vídeo sai publicado no perfil, com legenda,
  privacidade e interações. Antes da auditoria do TikTok, só “Só eu” (privado); sem o escopo, rascunho.
* **YouTube Shorts** (``youtube_posts.py``): fila, horários e aprovação próprios, na mesma agenda.
* **Buffer** (``buffer.py``): com a chave no ``.env``, o vídeo aprovado sai público no horário pelo Buffer.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.types import utcnow
from app.models.animations import AnimationProject
from app.models.clips import Clip
from app.models.projects import Project
from app.models.publishing import ACTIVE_STATUSES, AppSetting, ScheduledPost
from app.services.publishing import buffer, kwai, repeats, youtube_account, youtube_posts
from app.services.publishing import hashtags as hashtag_rules

logger = logging.getLogger(__name__)

SETTINGS_KEY = "publishing"
PLATFORM = "tiktok"
PLATFORM_LABELS = {"tiktok": "TikTok", "kwai": "Kwai", "youtube": "YouTube Shorts"}
CAPTION_MAX = 2200  # limite de legenda do TikTok (texto + hashtags)
LEAD_MINUTES = 10  # não agenda para daqui a menos de 10 min
SEARCH_DAYS = 60

WEEKDAYS = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
# Referência inicial (público brasileiro no TikTok): almoço e noite nos dias úteis; fim de semana
# começa mais tarde. Editável na tela de agenda.
DEFAULT_WINDOWS = {
    "0": ["12:00", "18:30", "21:00"],
    "1": ["12:00", "18:30", "21:00"],
    "2": ["12:00", "18:30", "21:00"],
    "3": ["12:00", "18:30", "21:00"],
    "4": ["12:00", "18:00", "21:30"],
    "5": ["11:00", "16:00", "20:30"],
    "6": ["10:30", "15:30", "19:30"],
}
DEFAULT_SETTINGS = {
    "timezone": "America/Sao_Paulo",
    "windows": DEFAULT_WINDOWS,
    "max_per_day": 3,
    "min_gap_minutes": 120,
    "default_hashtags": [],  # fixas do usuário: ocupam vaga entre as 5 (ver hashtags.py)
    # Padrões do post direto (P-2B); cada post pode mudar. Privacidade "SELF_ONLY" até a auditoria.
    "post_defaults": {
        "delivery": "auto",
        "privacy_level": "SELF_ONLY",
        "allow_comment": True,
        "allow_duet": False,
        "allow_stitch": False,
    },
    # Agendar sozinho o que fica pronto (cortes e vídeos do Studio), no próximo horário livre.
    "auto_schedule": {"clips": True, "studio": True},
    # Em quais contas do TikTok o automático agenda (vazio = só na conta padrão).
    "auto_accounts": [],
    # Fase A-1: o que entra sozinho na agenda só é postado depois do “Aprovar” do usuário.
    "require_approval": True,
}
DELIVERIES = ("auto", "buffer", "draft", "direct")
DELIVERY_LABELS = {
    "auto": "Automático",
    "buffer": "Buffer",
    "draft": "Rascunho",
    "direct": "Post direto",
}
PRIVACY_LABELS = {
    "PUBLIC_TO_EVERYONE": "Todo mundo",
    "MUTUAL_FOLLOW_FRIENDS": "Amigos",
    "FOLLOWER_OF_CREATOR": "Seguidores",
    "SELF_ONLY": "Só eu",
}
OPTION_KEYS = (
    "privacy_level",
    "allow_comment",
    "allow_duet",
    "allow_stitch",
    "brand_content",
    "brand_organic",
    "ai_generated",
)
STATUS_LABELS = {
    "pending": "Aguardando aprovação",
    "scheduled": "Agendado",
    "due": "Hora de postar",
    "publishing": "Enviando ao TikTok",
    "queued": "Agendado no Buffer",
    "sent": "Rascunho no TikTok",
    "published": "Postado",
    "failed": "Falhou",
    "cancelled": "Cancelado",
    "phone": "Publicando pelo celular",
}
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_STOP = {
    "sobre",
    "porque",
    "quando",
    "depois",
    "antes",
    "ainda",
    "nunca",
    "sempre",
    "muito",
    "muita",
    "esse",
    "essa",
    "isso",
    "aquele",
    "aquela",
    "como",
    "para",
    "pelo",
    "pela",
    "voce",
    "voces",
    "nossa",
    "nosso",
    "minha",
    "todos",
    "todas",
    "coisa",
    "coisas",
    "gente",
    "agora",
    "entao",
    "tambem",
    "sabia",
    "fazer",
    "ficar",
    "tinha",
    "estava",
    "pessoas",
    "pessoa",
    "melhor",
    "pessoal",
    "caras",
    "vamos",
    "parte",
    "galera",
    "assim",
    "aqui",
    "olha",
    "tipo",
    "mesmo",
    "outro",
    "outra",
    "onde",
    "qual",
    "quem",
    "seria",
    "sendo",
    "foram",
    "estao",
    "tenho",
    "temos",
    "fala",
    "falar",
    "disse",
    "dizer",
    "vai",
    "vou",
    "viu",
    "certo",
    "nada",
    "tudo",
    "cada",
    "desse",
    "dessa",
    "deste",
    "nesse",
    "nessa",
    "naquele",
    "quanto",
    "muitos",
    "muitas",
    "primeiro",
    "segunda",
}


# --------------------------------------------------------------------------- preferências
def get_preferences(db: Session) -> dict:
    row = db.get(AppSetting, SETTINGS_KEY)
    stored = row.value_json if row else {}
    prefs = {**DEFAULT_SETTINGS, **stored}
    prefs["auto_schedule"] = {**DEFAULT_SETTINGS["auto_schedule"], **(stored.get("auto_schedule") or {})}
    return prefs


def _zone(prefs: dict) -> ZoneInfo:
    try:
        return ZoneInfo(prefs.get("timezone") or DEFAULT_SETTINGS["timezone"])
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_SETTINGS["timezone"])


def validate_preferences(values: dict) -> dict:
    out = dict(values)
    try:
        ZoneInfo(out["timezone"])
    except (KeyError, ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError("invalid_timezone", "Fuso horário desconhecido.", 422) from exc
    windows = out.get("windows") or {}
    clean: dict[str, list[str]] = {}
    for day in map(str, range(7)):
        times = sorted({str(t).strip() for t in windows.get(day, [])})
        bad = [t for t in times if not _TIME_RE.match(t)]
        if bad:
            raise AppError(
                "invalid_time", f"Horário inválido em {WEEKDAYS[int(day)]}: {bad[0]} (use HH:MM).", 422
            )
        if len(times) > 8:
            raise AppError("too_many_times", f"No máximo 8 horários por dia ({WEEKDAYS[int(day)]}).", 422)
        clean[day] = times
    if not any(clean.values()):
        raise AppError("no_windows", "Deixe pelo menos um horário na semana.", 422)
    out["windows"] = clean
    if not 1 <= int(out.get("max_per_day", 0)) <= 10:
        raise AppError("invalid_settings", "Posts por dia: de 1 a 10.", 422)
    if not 0 <= int(out.get("min_gap_minutes", -1)) <= 720:
        raise AppError("invalid_settings", "Intervalo mínimo: de 0 a 720 minutos.", 422)
    out["max_per_day"] = int(out["max_per_day"])
    out["min_gap_minutes"] = int(out["min_gap_minutes"])
    out["default_hashtags"] = _clean_tags(out.get("default_hashtags") or [])
    out["post_defaults"] = _clean_defaults(out.get("post_defaults") or {})
    auto = {**DEFAULT_SETTINGS["auto_schedule"], **(out.get("auto_schedule") or {})}
    out["auto_schedule"] = {k: bool(auto[k]) for k in DEFAULT_SETTINGS["auto_schedule"]}
    out["auto_accounts"] = list(dict.fromkeys(str(a) for a in out.get("auto_accounts") or [] if a))[:20]
    out["require_approval"] = bool(out.get("require_approval", DEFAULT_SETTINGS["require_approval"]))
    return out


def _clean_defaults(values: dict) -> dict:
    base = dict(DEFAULT_SETTINGS["post_defaults"])
    delivery = values.get("delivery", base["delivery"])
    if delivery not in DELIVERIES:
        raise AppError("invalid_settings", "Modo de envio inválido.", 422)
    privacy = values.get("privacy_level", base["privacy_level"])
    if privacy not in PRIVACY_LABELS:
        raise AppError("invalid_settings", "Privacidade inválida.", 422)
    return {
        "delivery": delivery,
        "privacy_level": privacy,
        **{k: bool(values.get(k, base[k])) for k in ("allow_comment", "allow_duet", "allow_stitch")},
    }


def _clean_options(values: dict) -> dict:
    out: dict = {}
    for key, value in values.items():
        if key not in OPTION_KEYS or value is None:
            continue
        if key == "privacy_level":
            if value not in PRIVACY_LABELS:
                raise AppError("invalid_privacy", "Privacidade inválida.", 422)
            out[key] = value
        else:
            out[key] = bool(value)
    return out


def effective_options(post: ScheduledPost, prefs: dict) -> dict:
    """Opções do post direto: as do próprio post por cima dos padrões das preferências."""
    defaults = {k: v for k, v in (prefs.get("post_defaults") or {}).items() if k != "delivery"}
    base = {
        "brand_content": False,
        "brand_organic": False,
        "ai_generated": bool(post.animation_id),  # vídeo do Studio: feito com IA (só vai pelo Buffer)
        **defaults,
    }
    own = {k: v for k, v in (post.post_options_json or {}).items() if not k.startswith("_")}
    return {**base, **own}


def update_preferences(db: Session, values: dict) -> dict:
    prefs = validate_preferences({**get_preferences(db), **values})
    row = db.get(AppSetting, SETTINGS_KEY)
    if row is None:
        db.add(AppSetting(key=SETTINGS_KEY, value_json=prefs))
    else:
        row.value_json = prefs
    db.commit()
    return prefs


def preferences_view(db: Session) -> dict:
    prefs = get_preferences(db)
    return {**prefs, "weekdays": list(WEEKDAYS), "defaults": DEFAULT_SETTINGS}


# --------------------------------------------------------------------------- horários
def _acct(db: Session, account_id: str | None) -> str:
    """Conta efetiva de um post: a escolhida ou, sem escolha, a padrão (P-3A)."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    return account_id or tiktok_account.default_id(db) or ""


def _active_times(db: Session, exclude_id: str | None = None, account: str | None = None) -> list[datetime]:
    """Horários ocupados na fila da conta (cada conta tem a própria fila e o próprio teto diário)."""
    rows = db.execute(
        select(ScheduledPost.scheduled_at, ScheduledPost.account_id).where(
            ScheduledPost.status.in_(ACTIVE_STATUSES), ScheduledPost.id != (exclude_id or "")
        )
    ).all()
    target = _acct(db, account)
    return [when for when, acc in rows if _acct(db, acc) == target]


def next_free_slots(
    db: Session,
    count: int,
    *,
    after: datetime | None = None,
    taken: list[datetime] | None = None,
    prefs: dict | None = None,
    account: str | None = None,
    avoid: list[datetime] | None = None,
) -> list[datetime]:
    """Próximos ``count`` horários livres (UTC), respeitando faixas, teto diário e intervalo mínimo."""
    prefs = prefs or get_preferences(db)
    tz = _zone(prefs)
    start = max(after or utcnow(), utcnow()) + timedelta(minutes=LEAD_MINUTES)
    busy = sorted(taken if taken is not None else _active_times(db, account=account))
    gap = timedelta(minutes=prefs["min_gap_minutes"])
    per_day: dict[date, int] = {}
    for b in busy:
        d = b.astimezone(tz).date()
        per_day[d] = per_day.get(d, 0) + 1
    out: list[datetime] = []
    day = start.astimezone(tz).date()
    for _ in range(SEARCH_DAYS):
        for hhmm in prefs["windows"].get(str(day.weekday()), []):
            if len(out) >= count:
                return out
            h, m = map(int, hhmm.split(":"))
            local = datetime.combine(day, time(h, m), tzinfo=tz)
            slot = local.astimezone(start.tzinfo)
            if slot < start or per_day.get(day, 0) >= prefs["max_per_day"]:
                continue
            if any(abs(slot - b) < gap or slot == b for b in [*busy, *(avoid or [])]):
                continue
            out.append(slot)
            busy.append(slot)
            per_day[day] = per_day.get(day, 0) + 1
        day += timedelta(days=1)
    return out


# --------------------------------------------------------------------------- legenda
def _fold(text: str) -> str:
    from app.services.news.text import fold  # noqa: PLC0415

    return fold(text or "")


def _clean_tags(tags: list) -> list[str]:
    out: list[str] = []
    for t in tags:
        word = re.sub(r"[^\w]", "", str(t).strip().lstrip("#"))
        if word and f"#{word}".lower() not in {x.lower() for x in out}:
            out.append(f"#{word}")
    return out[:15]


def _llm(clip: Clip) -> dict:
    return (clip.score_breakdown_json or {}).get("llm") or {}


def suggest_hashtags(clip: Clip, defaults: list[str]) -> list[str]:
    """Hashtags do assunto (da IA, se ela avaliou o corte; senão até 3 palavras fortes do título),
    mais as hashtags fixas do usuário."""
    ai = _clean_tags(_llm(clip).get("hashtags") or [])
    if ai:
        return hashtag_rules.mix(ai, defaults)
    words = []
    for w in re.findall(r"[A-Za-zÀ-ÿ0-9]+", clip.suggested_title or ""):
        key = _fold(w).replace(" ", "")
        if len(key) >= 5 and key not in _STOP and key not in words:
            words.append(key)
    return hashtag_rules.mix([f"#{w}" for w in words[:3]], defaults)


def suggest_caption(clip: Clip) -> str:
    """Legenda escrita pela IA na seleção do corte (P-2C); sem ela, o título sugerido."""
    ai = " ".join(str(_llm(clip).get("caption") or "").split())
    return ai or " ".join((clip.suggested_title or "").split())


def _check_caption(caption: str, hashtags: list[str]) -> None:
    if len(caption) + len(" ".join(hashtags)) + 1 > CAPTION_MAX:
        raise AppError("caption_too_long", f"Legenda + hashtags passam de {CAPTION_MAX} caracteres.", 422)


def full_caption(post: ScheduledPost) -> str:
    return " ".join(x for x in (post.caption.strip(), " ".join(post.hashtags_json or [])) if x)


# --------------------------------------------------------------------------- fila
def _get_post(db: Session, post_id: str) -> ScheduledPost:
    post = db.get(ScheduledPost, post_id)
    if post is None:
        raise AppError("not_found", "Agendamento não encontrado.", 404)
    return post


def _ready_clip(db: Session, clip_id: str) -> Clip:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise AppError("not_found", "Corte não encontrado.", 404)
    if not clip.video_asset_id or clip.render_status not in ("rendered", "outdated"):
        raise AppError("not_rendered", "Gere o vídeo legendado do corte antes de agendar.", 409)
    return clip


def _source_posts(
    db: Session, *, clip_id: str | None = None, animation_id: str | None = None, active: bool = True
) -> list[ScheduledPost]:
    """Posts de um corte ou de um vídeo do Studio (``active``: só os que ainda estão na fila)."""
    column = ScheduledPost.clip_id if clip_id else ScheduledPost.animation_id
    stmt = select(ScheduledPost).where(
        column == (clip_id or animation_id), ScheduledPost.platform == PLATFORM
    )
    if active:
        stmt = stmt.where(ScheduledPost.status.in_(ACTIVE_STATUSES))
    return list(db.scalars(stmt).unique().all())


def _clip_posts(db: Session, clip_id: str) -> list[ScheduledPost]:
    return _source_posts(db, clip_id=clip_id)


def _posts_like(db: Session, post: ScheduledPost) -> list[ScheduledPost]:
    """Os outros posts ativos do mesmo vídeo (corte ou Studio)."""
    return _source_posts(db, clip_id=post.clip_id, animation_id=post.animation_id)


def _repeat(
    db: Session, account: str | None, *, clip_id: str | None = None, animation_id: str | None = None
) -> ScheduledPost | None:
    """O post que já levou (ou vai levar) este vídeo ao perfil desta conta."""
    new = ScheduledPost(clip_id=clip_id, animation_id=animation_id, platform=PLATFORM, account_id=account)
    return repeats.find(db, new)


def _check_account(db: Session, account_id: str | None) -> str | None:
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    if account_id and account_id not in (*tiktok_account.account_ids(db), *buffer.own_accounts(db)):
        raise AppError("unknown_account", "Essa conta do TikTok não está conectada.", 422)
    return account_id or None


def parse_when(value: datetime, prefs: dict) -> datetime:
    """Horário vindo da tela: sem fuso = horário local do usuário."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=_zone(prefs))
    return value.astimezone(utcnow().tzinfo)


def _first_status(db: Session, account_id: str | None, pending: bool = False) -> str:
    """Pelo Buffer o vídeo sai público sem mais nenhum toque: todo post novo espera o “Aprovar”."""
    wanted = (get_preferences(db).get("post_defaults") or {}).get("delivery", "auto")
    via_buffer = wanted in ("auto", "buffer") and buffer.ready(db, account_id)
    if pending or via_buffer or buffer.is_own(account_id):
        return "pending"
    return "scheduled"


def schedule_clip(
    db: Session,
    clip_id: str,
    *,
    when: datetime | None = None,
    caption: str | None = None,
    hashtags: list[str] | None = None,
    account_id: str | None = None,
) -> ScheduledPost:
    clip = _ready_clip(db, clip_id)
    account_id = _check_account(db, account_id)
    repeats.refuse(db, _repeat(db, account_id, clip_id=clip.id))
    prefs = get_preferences(db)
    if when is None:
        # o mesmo corte em outra conta fica longe no tempo (evita parecer spam para o TikTok)
        avoid = [p.scheduled_at for p in _clip_posts(db, clip.id)]
        slots = next_free_slots(db, 1, prefs=prefs, account=account_id, avoid=avoid)
        if not slots:
            raise AppError("no_slots", "Não há horário livre nos próximos 60 dias. Ajuste as faixas.", 409)
        when = slots[0]
    else:
        when = parse_when(when, prefs)
        if when < utcnow() + timedelta(minutes=1):
            raise AppError("past_time", "Escolha um horário no futuro.", 422)
    tags = (
        _clean_tags(hashtags) if hashtags is not None else suggest_hashtags(clip, prefs["default_hashtags"])
    )
    text = (caption if caption is not None else suggest_caption(clip)).strip()
    _check_caption(text, tags)
    post = ScheduledPost(
        clip_id=clip.id,
        project_id=clip.project_id,
        platform=PLATFORM,
        scheduled_at=when,
        caption=text,
        hashtags_json=tags,
        status=_first_status(db, account_id),
        mode="manual",
        account_id=account_id,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    kwai.mirror(db, [post])
    return post


def schedule_project(
    db: Session,
    project_id: str,
    clip_ids: list[str] | None = None,
    account_id: str | None = None,
    *,
    pending: bool = False,
) -> list[ScheduledPost]:
    """Agenda os cortes prontos do projeto (os que ainda não estão na agenda), pela ordem de potencial."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError("not_found", "Projeto não encontrado.", 404)
    clips = sorted(
        (
            c
            for c in project.clips
            if (clip_ids is None or c.id in clip_ids)
            and c.video_asset_id
            and c.render_status in ("rendered", "outdated")
            and _repeat(db, account_id, clip_id=c.id) is None
        ),
        key=lambda c: c.rank,
    )
    if not clips:
        raise AppError(
            "nothing_to_schedule", "Nenhum corte pronto fora da agenda (gere os vídeos antes).", 409
        )
    account_id = _check_account(db, account_id)
    prefs = get_preferences(db)
    busy = _active_times(db, account=account_id)
    status = _first_status(db, account_id, pending)
    posts = []
    for clip in clips:
        # longe só do mesmo corte em outra conta: as filas das contas andam juntas, com cortes trocados
        avoid = [p.scheduled_at for p in _clip_posts(db, clip.id)]
        slots = next_free_slots(db, 1, taken=busy, prefs=prefs, account=account_id, avoid=avoid)
        if not slots:
            break
        when = slots[0]
        busy.append(when)
        tags = suggest_hashtags(clip, prefs["default_hashtags"])
        post = ScheduledPost(
            clip_id=clip.id,
            project_id=project.id,
            platform=PLATFORM,
            scheduled_at=when,
            caption=suggest_caption(clip),
            hashtags_json=tags,
            status=status,
            mode="manual",
            account_id=account_id,
        )
        db.add(post)
        posts.append(post)
    db.commit()
    kwai.mirror(db, posts)
    return posts


def _ready_animation(db: Session, animation_id: str) -> AnimationProject:
    p = db.get(AnimationProject, animation_id)
    if p is None:
        raise AppError("not_found", "Projeto do Studio não encontrado.", 404)
    if not p.video_storage_key or p.render_status in ("queued", "rendering"):
        raise AppError("not_rendered", "Gere o vídeo do Studio antes de agendar.", 409)
    return p


def suggest_animation_caption(p: AnimationProject) -> str:
    """Legenda do vídeo do Studio: o título; numa série, o episódio e a chamada para o próximo."""
    story = (p.script_json or {}).get("story") or {}
    ep = story.get("episode") or {}
    parts = [" ".join((p.title or "").split())]
    if ep.get("number") and ep.get("title"):
        parts = [f"{story.get('series') or p.title} | Ep. {ep['number']}: {ep['title']}"]
    if ep.get("cta"):
        parts.append(str(ep["cta"]).strip())
    maquete = (p.script_json or {}).get("diorama") or {}
    parts += [s["text"].capitalize() for s in maquete.get("scenes") or [] if s.get("type") == "pergunta"][:1]
    return " ".join(x for x in parts if x)[:300]


def suggest_animation_hashtags(p: AnimationProject, defaults: list[str], caption: str = "") -> list[str]:
    ai = hashtag_rules.ai_tags(p, caption)
    if ai:
        return hashtag_rules.mix(ai, defaults)
    words = []
    for w in re.findall(r"[A-Za-zÀ-ÿ0-9]+", p.title or ""):
        key = _fold(w).replace(" ", "")
        if len(key) >= 5 and key not in _STOP and key not in words:
            words.append(key)
    return hashtag_rules.mix(hashtag_rules.local_tags(p, words), defaults)


def schedule_animation(
    db: Session,
    animation_id: str,
    *,
    when: datetime | None = None,
    caption: str | None = None,
    hashtags: list[str] | None = None,
    account_id: str | None = None,
    pending: bool = False,
) -> ScheduledPost:
    """Agenda o vídeo de um projeto do Studio IA (mesma fila, horários e envio dos cortes)."""
    p = _ready_animation(db, animation_id)
    account_id = _check_account(db, account_id)
    repeats.refuse(db, _repeat(db, account_id, animation_id=p.id))
    prefs = get_preferences(db)
    if when is None:
        avoid = [x.scheduled_at for x in _source_posts(db, animation_id=p.id)]
        slots = next_free_slots(db, 1, prefs=prefs, account=account_id, avoid=avoid)
        if not slots:
            raise AppError("no_slots", "Não há horário livre nos próximos 60 dias. Ajuste as faixas.", 409)
        when = slots[0]
    else:
        when = parse_when(when, prefs)
        if when < utcnow() + timedelta(minutes=1):
            raise AppError("past_time", "Escolha um horário no futuro.", 422)
    text = (caption if caption is not None else suggest_animation_caption(p)).strip()
    tags = (
        _clean_tags(hashtags)
        if hashtags is not None
        else suggest_animation_hashtags(p, prefs["default_hashtags"], text)
    )
    _check_caption(text, tags)
    post = ScheduledPost(
        animation_id=p.id,
        platform=PLATFORM,
        scheduled_at=when,
        caption=text,
        hashtags_json=tags,
        status=_first_status(db, account_id, pending),
        mode="manual",
        account_id=account_id,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    kwai.mirror(db, [post])
    return post


AUTO_DONE_KEY = "publishing_auto_done"
AUTO_DONE_MAX = 5000


def _auto_done(db: Session) -> list[str]:
    """Cortes e vídeos do Studio que já foram para a agenda sozinhos (não voltam se o usuário tirar)."""
    row = db.get(AppSetting, AUTO_DONE_KEY)
    return list((row.value_json or {}).get("ids") or []) if row else []


def _mark_auto(db: Session, ids: list[str]) -> None:
    done = [*(_auto_done(db)), *ids][-AUTO_DONE_MAX:]
    row = db.get(AppSetting, AUTO_DONE_KEY)
    if row is None:
        db.add(AppSetting(key=AUTO_DONE_KEY, value_json={"ids": done}))
    else:
        row.value_json = {"ids": done}
    db.commit()


def _auto_on(db: Session, kind: str) -> bool:
    return bool(get_preferences(db)["auto_schedule"].get(kind)) and _connected(db)


def _auto_accounts(db: Session) -> list[str | None]:
    """Contas em que o automático agenda: as escolhidas que seguem conectadas; senão, só a padrão."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    known = {*tiktok_account.account_ids(db), *buffer.own_accounts(db)}
    chosen = [a for a in get_preferences(db)["auto_accounts"] if a in known]
    return chosen or [None]


def _needs_approval(db: Session) -> bool:
    return bool(get_preferences(db).get("require_approval", True))


def _group(db: Session, post: ScheduledPost, status: str) -> list[ScheduledPost]:
    """O post e os irmãos do mesmo vídeo (outras contas do TikTok e o Kwai) no mesmo estado."""
    column = ScheduledPost.clip_id if post.clip_id else ScheduledPost.animation_id
    stmt = select(ScheduledPost).where(
        column == (post.clip_id or post.animation_id),
        ScheduledPost.status == status,
        ScheduledPost.platform != youtube_posts.PLATFORM,  # o YouTube tem aprovação própria
    )
    return list(db.scalars(stmt).unique().all())


def needs_privacy_choice(db: Session, post: ScheduledPost, prefs: dict | None = None) -> bool:
    """Vai sair como post direto público possível (app auditado)? Então o TikTok exige que o usuário
    escolha a privacidade nesse post (sem valor padrão) — a escolha é feita no “Aprovar”."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    if post.platform == kwai.PLATFORM or not tiktok_account.audited():
        return False
    try:
        return resolve_delivery(db, post, prefs) == "direct"
    except AppError:
        return False


def _apply_approval_options(db: Session, group: list[ScheduledPost], options: dict | None) -> None:
    prefs = get_preferences(db)
    chosen = _clean_options(options or {})
    for p in group:
        if p.platform == kwai.PLATFORM:
            continue
        merged = {**(p.post_options_json or {}), **chosen}
        if merged.get("brand_content") and merged.get("privacy_level") == "SELF_ONLY":
            raise AppError(
                "brand_private", "Conteúdo de marca (parceria paga) não pode ser postado como “Só eu”.", 422
            )
        if needs_privacy_choice(db, p, prefs) and not merged.get("privacy_level"):
            raise AppError("privacy_required", "Escolha quem pode ver o vídeo antes de aprovar.", 422)
        p.post_options_json = merged
        if send_via(db, p, prefs) == buffer.MODE:
            buffer.approve(db, p)


def approve_post(db: Session, post_id: str, options: dict | None = None) -> list[ScheduledPost]:
    """“Aprovar”: o vídeo vai para a fila de envio (TikTok e Kwai juntos). Se o horário passou
    enquanto esperava, ganha o próximo horário livre. ``options``: privacidade e interações do post
    direto, escolhidas pelo usuário na aprovação (obrigatório depois da auditoria)."""
    post = _get_post(db, post_id)
    if post.status != "pending":
        raise AppError("not_pending", "Esse post não está aguardando aprovação.", 409)
    if post.platform == youtube_posts.PLATFORM:
        return [youtube_posts.approve(db, post)]
    repeats.refuse(db, repeats.ahead(db, post))
    group = _group(db, post, "pending")
    _apply_approval_options(db, group, options)
    now = utcnow()
    prefs = get_preferences(db)
    moved: dict[datetime, datetime] = {}  # horário antigo → novo (o Kwai acompanha o TikTok)
    for p in sorted(group, key=lambda x: (x is not post, x.platform == kwai.PLATFORM)):
        if p is not post and (other := repeats.ahead(db, p)):  # o irmão repetido fica esperando o usuário
            p.last_error = repeats.message(db, other)
            continue
        when = p.scheduled_at if p.scheduled_at.tzinfo else p.scheduled_at.replace(tzinfo=UTC)
        if when < now + timedelta(minutes=LEAD_MINUTES):
            if p.platform == kwai.PLATFORM and when in moved:
                p.scheduled_at = moved[when]
            else:
                taken = _active_times(db, exclude_id=p.id, account=p.account_id)
                # o mesmo vídeo em outra conta continua longe no tempo
                avoid = [x.scheduled_at for x in _posts_like(db, p) if x.id != p.id]
                slots = next_free_slots(db, 1, taken=taken, prefs=prefs, account=p.account_id, avoid=avoid)
                if not slots:
                    raise AppError(
                        "no_slots", "Não há horário livre nos próximos 60 dias. Ajuste as faixas.", 409
                    )
                moved[when] = slots[0]
                p.scheduled_at = slots[0]
        p.status = "scheduled"
        p.last_error = None
    db.commit()
    return group


def reject_post(db: Session, post_id: str) -> list[ScheduledPost]:
    """“Recusar”: o vídeo sai da agenda (TikTok e Kwai) e não volta sozinho."""
    post = _get_post(db, post_id)
    if post.status != "pending":
        raise AppError("not_pending", "Esse post não está aguardando aprovação.", 409)
    group = [post] if post.platform == youtube_posts.PLATFORM else _group(db, post, "pending")
    for p in group:
        p.status = "cancelled"
    db.commit()
    return group


def approve_many(db: Session, post_ids: list[str], options: dict | None = None) -> int:
    """“Aprovar todos”: devolve quantos posts (TikTok + Kwai) foram para a fila."""
    done: set[str] = set()
    for pid in post_ids:
        post = db.get(ScheduledPost, pid)
        if pid in done or post is None or post.status != "pending":
            continue
        try:
            done |= {p.id for p in approve_post(db, pid, options)}
        except AppError as exc:
            if exc.code != repeats.CODE:
                raise
            post.last_error = exc.message  # os outros seguem; este mostra por que ficou
            db.commit()
    return len(done)


def auto_schedule_clips(db: Session, project_id: str) -> int:
    """Depois do render dos cortes: os prontos que nunca foram para a agenda entram sozinhos, pela ordem
    de potencial, em cada conta escolhida. Nunca levanta erro (o render já terminou bem). Devolve
    quantos posts agendou."""
    try:
        if not _auto_on(db, "clips"):
            return 0
        project = db.get(Project, project_id)
        if project is None:
            return 0
        done = set(_auto_done(db))
        fresh = [
            c.id
            for c in project.clips
            if c.video_asset_id
            and c.render_status == "rendered"
            and c.id not in done
            and not _source_posts(db, clip_id=c.id, active=False)
        ]
        if not fresh:
            return 0
        total = 0
        for account in _auto_accounts(db):
            try:
                posts = schedule_project(db, project_id, fresh, account, pending=_needs_approval(db))
            except Exception:  # noqa: BLE001 - o problema de uma conta não tira o vídeo das outras
                logger.exception("Agendamento automático dos cortes falhou em uma conta")
                db.rollback()
                continue
            _mark_auto(db, [p.clip_id for p in posts if p.clip_id and p.clip_id not in done])
            done |= {p.clip_id for p in posts}
            total += len(posts)
        return total
    except Exception:  # noqa: BLE001
        logger.exception("Agendamento automático dos cortes falhou")
        db.rollback()
        return 0


def auto_schedule_animation(db: Session, animation_id: str) -> ScheduledPost | None:
    """Depois do render do Studio: o vídeo entra sozinho na agenda de cada conta escolhida (uma vez só
    por projeto), em horários diferentes e com o mesmo texto. Devolve o primeiro post."""
    try:
        if not _auto_on(db, "studio") or animation_id in _auto_done(db):
            return None
        if _source_posts(db, animation_id=animation_id, active=False):
            return None
        first = None
        for account in _auto_accounts(db):
            try:
                post = schedule_animation(
                    db,
                    animation_id,
                    caption=first.caption if first else None,
                    hashtags=first.hashtags_json if first else None,
                    account_id=account,
                    pending=_needs_approval(db),
                )
            except Exception:  # noqa: BLE001 - o problema de uma conta não tira o vídeo das outras
                logger.exception("Agendamento automático do Studio falhou em uma conta")
                db.rollback()
                continue
            if first is None:
                first = post
                _mark_auto(db, [animation_id])
        return first
    except Exception:  # noqa: BLE001
        logger.exception("Agendamento automático do vídeo do Studio falhou")
        db.rollback()
        return None


def update_post(
    db: Session,
    post_id: str,
    *,
    when: datetime | None = None,
    caption: str | None = None,
    hashtags: list[str] | None = None,
    delivery: str | None = None,
    options: dict | None = None,
    account_id: str | None = None,
    title: str | None = None,
) -> ScheduledPost:
    post = _get_post(db, post_id)
    if post.platform == youtube_posts.PLATFORM:
        return youtube_posts.update(
            db, post, when=when, title=title, caption=caption, hashtags=hashtags, options=options
        )
    if post.status not in ("pending", "scheduled", "due", "failed", buffer.QUEUED):
        raise AppError("not_editable", "Esse agendamento não pode mais ser alterado.", 409)
    held = buffer.holds(post)  # já está no Buffer: sai de lá e volta com as mudanças
    if post.platform == kwai.PLATFORM:  # Kwai: só perfil, texto e horário (o envio é manual)
        delivery = options = None
        if account_id is not None and account_id != post.account_id:
            new = kwai.check_profile(db, account_id)
            if kwai._has_twin(db, post, new):  # noqa: SLF001
                raise AppError("already_scheduled", "Este vídeo já saiu ou está na agenda desse Kwai.", 409)
            post.account_id = new
        account_id = None
    if account_id is not None:
        new = _check_account(db, account_id)
        if _acct(db, new) != _acct(db, post.account_id):
            other = _repeat(db, new, clip_id=post.clip_id, animation_id=post.animation_id)
            repeats.refuse(db, other if other is not post else None)
            post.account_id = new
            post.post_options_json = {
                k: v for k, v in (post.post_options_json or {}).items() if k != "username"
            }
    if delivery is not None:
        if delivery not in DELIVERIES:
            raise AppError("invalid_delivery", "Modo de envio inválido.", 422)
        post.delivery = delivery
    if options is not None:
        merged = {**(post.post_options_json or {}), **_clean_options(options)}
        if merged.get("brand_content") and merged.get("privacy_level") == "SELF_ONLY":
            raise AppError(
                "brand_private", "Conteúdo de marca (parceria paga) não pode ser postado como “Só eu”.", 422
            )
        post.post_options_json = merged
    if caption is not None:
        post.caption = caption.strip()
    if hashtags is not None:
        post.hashtags_json = _clean_tags(hashtags)
    _check_caption(post.caption, post.hashtags_json)
    if when is not None:
        when = parse_when(when, get_preferences(db))
        if when < utcnow() + timedelta(minutes=1):
            raise AppError("past_time", "Escolha um horário no futuro.", 422)
        post.scheduled_at = when
        if post.status != "pending":  # mudar o horário não aprova
            post.status = "scheduled"
        post.due_at = None
        post.last_error = None
    if held:
        leave_buffer(db, post)
        post.status = "scheduled"
    elif buffer.info(post):
        buffer.clear(post)  # mudou algo: tenta de novo já, sem esperar o intervalo
    db.commit()
    return post


def leave_buffer(db: Session, post: ScheduledPost) -> None:
    """Tira o post do Buffer antes de mudar algo aqui. Se já saiu publicado, registra e avisa."""
    if not buffer.holds(post):
        return
    if buffer.withdraw(db, post):
        post_id = post.id
        db.rollback()  # as mudanças pedidas não valem mais: o vídeo já foi ao ar
        post = _get_post(db, post_id)
        buffer.mark_sent(post)
        db.commit()
        raise AppError("already_published", "Este vídeo já foi publicado pelo Buffer.", 409)
    buffer.clear(post)


def cancel_post(db: Session, post_id: str) -> ScheduledPost:
    post = _get_post(db, post_id)
    if post.status not in ACTIVE_STATUSES and post.status != "failed":
        raise AppError("not_cancellable", "Esse agendamento já foi concluído.", 409)
    if post.status == "publishing" and post.mode == buffer.MODE:
        raise AppError("busy", "O envio ao Buffer está em andamento; aguarde terminar.", 409)
    if post.platform == youtube_posts.PLATFORM:
        youtube_posts.withdraw(db, post)
    leave_buffer(db, post)
    post.status = "cancelled"
    db.commit()
    return post


def mark_published(db: Session, post_id: str) -> ScheduledPost:
    """O usuário postou à mão (ou finalizou o rascunho no app do TikTok)."""
    post = _get_post(db, post_id)
    if post.status in ("published", "cancelled"):
        raise AppError("not_editable", "Esse agendamento já foi concluído.", 409)
    if post.platform == youtube_posts.PLATFORM:
        raise AppError("youtube_auto", "No YouTube, quem confirma a publicação é o próprio canal.", 409)
    if post.status == "publishing" and post.mode == buffer.MODE:
        raise AppError("busy", "O envio ao Buffer está em andamento; aguarde terminar.", 409)
    if buffer.holds(post) and not buffer.withdraw(db, post):  # postou à mão: não pode sair de novo
        buffer.clear(post)
        post.mode = "manual"
    post.status = "published"
    post.done_at = utcnow()
    db.commit()
    return post


def delete_post(db: Session, post_id: str) -> None:
    post = _get_post(db, post_id)
    if post.status == "publishing":
        raise AppError("busy", "O envio está em andamento; aguarde terminar.", 409)
    if post.platform == youtube_posts.PLATFORM:
        youtube_posts.withdraw(db, post)
    leave_buffer(db, post)
    db.delete(post)
    db.commit()


# --------------------------------------------------------------------------- leitura
def _status_label(post: ScheduledPost, options: dict) -> str:
    if post.platform == kwai.PLATFORM and post.status == "due":
        return "Hora de postar no Kwai"
    if post.platform == youtube_posts.PLATFORM and post.status in youtube_posts.LABELS:
        return youtube_posts.LABELS[post.status]
    if post.status == "publishing" and post.mode == buffer.MODE:
        return "Enviando ao Buffer"
    if post.status == "sent" and post.mode == "direct":
        return "Publicando no TikTok"
    if post.status == "published" and post.mode == "direct":
        return "Postado (só eu)" if options.get("privacy_level") == "SELF_ONLY" else "Postado"
    return STATUS_LABELS.get(post.status, post.status)


def send_via(db: Session, post: ScheduledPost, prefs: dict | None = None) -> str | None:
    """Por onde o post sai hoje: buffer, direct ou draft (``None``: à mão, ou o modo não está liberado)."""
    if post.platform != PLATFORM:
        return None
    if buffer.holds(post):
        return buffer.MODE
    try:
        return resolve_delivery(db, post, prefs)
    except AppError:
        return None


def post_view(
    post: ScheduledPost,
    prefs: dict,
    project_titles: dict[str, str],
    accounts: dict[str, str] | None = None,
    default_account: str | None = None,
) -> dict:
    tz = _zone(prefs)
    clip = post.clip
    anim = post.animation if post.animation_id else None
    options = effective_options(post, prefs)
    local = post.scheduled_at.astimezone(tz)
    if anim is not None:
        base = f"/api/v1/animations/{post.animation_id}/video"
        media = {"video_url": base, "cover_url": None, "download_url": f"{base}?download=true"}
    else:
        media = {
            "video_url": f"/api/v1/clips/{post.clip_id}/video",
            "cover_url": f"/api/v1/clips/{post.clip_id}/cover"
            if clip and (clip.cover_json or {}).get("intro_seconds")
            else None,
            "download_url": f"/api/v1/clips/{post.clip_id}/download",
        }
    return {
        "id": post.id,
        "kind": "studio" if post.animation_id else "clip",
        "clip_id": post.clip_id,
        "animation_id": post.animation_id,
        "project_id": post.project_id or post.animation_id,
        "project_title": project_titles.get(post.project_id or post.animation_id or "", ""),
        "clip_title": (anim.title if anim else clip.suggested_title if clip else "") or "",
        "clip_rank": clip.rank if clip else None,
        "duration_seconds": _duration(post),
        "platform": post.platform,
        "platform_label": PLATFORM_LABELS.get(post.platform, post.platform),
        "youtube_title": youtube_posts.title_for(post) if post.platform == youtube_posts.PLATFORM else None,
        "kwai_title": kwai.title_for(post) if post.platform == kwai.PLATFORM else None,
        "kwai_text": kwai.text_for(post) if post.platform == kwai.PLATFORM else None,
        "scheduled_at": post.scheduled_at,
        "local_time": local.strftime("%Y-%m-%dT%H:%M"),
        "local_label": f"{WEEKDAYS[local.weekday()]}, {local:%d/%m} às {local:%H:%M}",
        "caption": post.caption,
        "hashtags": post.hashtags_json or [],
        "full_caption": full_caption(post),
        "status": post.status,
        "status_label": _status_label(post, options),
        "mode": post.mode,
        "delivery": post.delivery or "auto",
        "delivery_label": DELIVERY_LABELS.get(post.delivery or "auto", post.delivery),
        "post_options": options,
        "post_url": post.post_url,
        "send_via": None,
        "buffer_channel": None,
        "account_id": post.account_id or (default_account if post.platform == PLATFORM else None),
        "account_name": (accounts or {}).get(
            post.account_id or (default_account or "" if post.platform == PLATFORM else "")
        ),
        "account_missing": bool(post.account_id and accounts is not None and post.account_id not in accounts),
        "account_kind": post.platform,
        "attempts": post.attempts,
        "last_error": post.last_error,
        "due_at": post.due_at,
        "done_at": post.done_at,
        **media,
    }


def _duration(post: ScheduledPost) -> float | None:
    if post.animation_id:
        return post.animation.video_duration_seconds if post.animation else None
    return post.clip.duration_seconds if post.clip else None


def _titles(db: Session, posts: list[ScheduledPost]) -> dict[str, str]:
    ids = {p.project_id for p in posts if p.project_id}
    out = dict(db.execute(select(Project.id, Project.title).where(Project.id.in_(ids))).all()) if ids else {}
    for p in posts:
        if p.animation_id and p.animation is not None:
            out[p.animation_id] = f"Studio IA: {p.animation.title}"
    return out


def views(db: Session, posts: list[ScheduledPost]) -> list[dict]:
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    prefs = get_preferences(db)
    titles = _titles(db, posts)
    names = {
        **tiktok_account.account_names(db),
        **buffer.channel_names(db),
        **kwai.profile_names(db),
        **youtube_account.names(db),
    }
    default = tiktok_account.default_id(db)
    out = []
    for p in posts:
        view = post_view(p, prefs, titles, names, default)
        if p.platform == PLATFORM:
            channel = buffer.route(db, p.account_id)
            view["send_via"] = send_via(db, p, prefs)
            view["buffer_channel"] = channel["name"] if channel else None
            if buffer.holds(p):  # o canal em que ele já está
                view["buffer_channel"] = buffer.info(p).get("channel_name")
        out.append(view)
    return out


def list_posts(db: Session, *, include_done: bool = False, project_id: str | None = None) -> dict:
    stmt = select(ScheduledPost).order_by(ScheduledPost.scheduled_at)
    if not include_done:
        stmt = stmt.where(ScheduledPost.status.in_((*ACTIVE_STATUSES, "failed", "sent")))
    if project_id:  # projeto de cortes ou do Studio
        stmt = stmt.where(
            or_(ScheduledPost.project_id == project_id, ScheduledPost.animation_id == project_id)
        )
    posts = list(db.scalars(stmt).unique().all())
    items = views(db, posts)
    return {
        "items": items,
        "due_count": sum(1 for p in posts if p.status == "due"),
        "pending_count": sum(1 for p in posts if p.status == "pending" and p.platform != kwai.PLATFORM),
        "due_kwai": sum(1 for p in posts if p.status == "due" and p.platform == kwai.PLATFORM),
        "connected": _connected(db),
        "next_slots": [s.isoformat() for s in next_free_slots(db, 3)],
    }


def _connected(db: Session) -> bool:
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    return tiktok_account.is_connected(db) or buffer.is_active(db)


def get_view(db: Session, post: ScheduledPost) -> dict:
    return views(db, [post])[0]


def forget(
    db: Session,
    *,
    clip_id: str | None = None,
    project_id: str | None = None,
    animation_id: str | None = None,
) -> None:
    """Remove da agenda os posts de um corte/projeto que vai ser apagado (o SQLite não faz cascata)."""
    from sqlalchemy import delete  # noqa: PLC0415

    if clip_id:
        where = ScheduledPost.clip_id == clip_id
    elif project_id:
        where = ScheduledPost.project_id == project_id
    elif animation_id:
        where = ScheduledPost.animation_id == animation_id
    else:
        return
    posts = list(db.scalars(select(ScheduledPost).where(where)).unique().all())
    if any(p.status == "publishing" and p.mode in (buffer.MODE, youtube_posts.MODE) for p in posts):
        raise AppError("busy", "O vídeo está sendo enviado; aguarde terminar.", 409)
    for post in posts:  # o que está agendado no YouTube sai do canal junto (senão seria publicado)
        if post.platform == youtube_posts.PLATFORM:
            youtube_posts.withdraw(db, post)
    if buffer.configured():  # o que está agendado no Buffer sai de lá junto (senão seria publicado)
        for post in posts:
            if buffer.holds(post):
                buffer.withdraw(db, post)
    db.execute(delete(ScheduledPost).where(where))


# --------------------------------------------------------------------------- agendador
MAX_ATTEMPTS = 3
RETRY_MINUTES = 5
SENDS_PER_TICK = 3  # limite do TikTok: 6 pedidos/min por conta (cada envio usa 1–2)
STATUS_POLL_DAYS = 7


def run_due(db: Session, now: datetime | None = None) -> int:
    """Chegou a hora de um post.

    * TikTok conectado: envia o vídeo como rascunho para a caixa de entrada do app (o usuário cola a
      legenda e publica). Falhou: tenta de novo em 5 min, até 3 vezes; depois vira “hora de postar”.
    * Sem conexão: vira “hora de postar” (o usuário publica à mão com o vídeo e a legenda prontos).
    """
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    now = now or utcnow()
    sent = buffer.run(db, now)  # os aprovados vão antes da hora: quem publica no horário é o Buffer
    posts = list(
        db.scalars(
            select(ScheduledPost)
            .where(
                ScheduledPost.status == "scheduled",
                ScheduledPost.scheduled_at <= now,
                ScheduledPost.platform != youtube_posts.PLATFORM,  # youtube_posts.run cuida deles
            )
            .order_by(ScheduledPost.scheduled_at)
        )
        .unique()
        .all()
    )
    posts = [p for p in posts if p.platform == kwai.PLATFORM or not buffer.owns(db, p)]
    manual = [p for p in posts if p.platform == kwai.PLATFORM]  # Kwai: sempre o usuário posta
    for post in manual:
        post.status = "due"
        post.due_at = now
    if manual:
        db.commit()
    posts = [p for p in posts if p not in manual]
    late = [p for p in posts if _too_late(p, now)]
    for post in late:
        _reschedule_late(db, post, now)
    posts = [p for p in posts if p not in late]
    if late:
        db.commit()
    if not posts:
        return sent + len(manual) + len(late)
    offline = [p for p in posts if not tiktok_account.is_connected(db, p.account_id)]
    for post in offline:
        post.status = "due"
        post.due_at = now
        if post.account_id and tiktok_account.is_connected(db):
            post.last_error = (
                "A conta escolhida para este post foi desconectada. Escolha outra e envie de novo."
            )
    if offline:
        db.commit()
    online = [p for p in posts if p not in offline]
    for post in online[:SENDS_PER_TICK]:
        deliver(db, post, now)
    return sent + len(manual) + len(late) + len(offline) + min(len(online), SENDS_PER_TICK)


LATE_TOLERANCE = timedelta(minutes=30)


def _too_late(post: ScheduledPost, now: datetime) -> bool:
    """Passou muito da hora (o AutoClips estava desligado): não posta fora do horário escolhido."""
    when = post.scheduled_at if post.scheduled_at.tzinfo else post.scheduled_at.replace(tzinfo=UTC)
    return now - when > LATE_TOLERANCE


def _reschedule_late(db: Session, post: ScheduledPost, now: datetime) -> None:
    prefs = get_preferences(db)
    tz = _zone(prefs)
    missed = post.scheduled_at if post.scheduled_at.tzinfo else post.scheduled_at.replace(tzinfo=UTC)
    taken = _active_times(db, exclude_id=post.id, account=post.account_id)
    slots = next_free_slots(db, 1, after=now, taken=taken, prefs=prefs, account=post.account_id)
    label = missed.astimezone(tz).strftime("%d/%m às %H:%M")
    if not slots:  # agenda lotada: o usuário decide
        post.status = "due"
        post.due_at = now
        post.last_error = f"O AutoClips estava desligado em {label}: escolha um novo horário."
        return
    post.scheduled_at = slots[0]
    post.last_error = (
        f"O AutoClips estava desligado em {label}: remarcado para "
        f"{slots[0].astimezone(tz).strftime('%d/%m às %H:%M')}."
    )


def resolve_delivery(db: Session, post: ScheduledPost, prefs: dict | None = None) -> str:
    """buffer, draft ou direct. "auto" segue o padrão das preferências e prefere o Buffer, se ele atender a
    conta; direto só se a conta permitir."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    prefs = prefs or get_preferences(db)
    wanted = (
        post.delivery
        if post.delivery in ("buffer", "draft", "direct")
        else (prefs.get("post_defaults") or {}).get("delivery", "auto")
    )
    own = buffer.is_own(post.account_id)  # sem login do TikTok aqui: só existe o caminho do Buffer
    if (own or wanted in ("auto", "buffer")) and buffer.ready(db, post.account_id):
        return "buffer"
    if own or wanted == "buffer":
        raise AppError(
            "buffer_not_ready",
            "O Buffer não está pronto para esta conta: veja o painel do Buffer na Agenda.",
            409,
        )
    if wanted == "draft":
        return "draft"
    if wanted != "direct" and not tiktok_account.audited():
        # Sem auditoria o TikTok só aceita post direto em conta PRIVADA (e o vídeo sai "Só eu"). No
        # automático o vídeo vai para a caixa de entrada: a conta pode ser pública e o usuário publica
        # para "Todos" com um toque. Depois da auditoria, o automático volta a ser post direto.
        return "draft"
    if wanted == "direct" and not tiktok_account.can_direct_post(db, post.account_id):
        raise AppError(
            "tiktok_no_direct",
            "Post direto não liberado: ligue o Direct Post no portal do TikTok e reconecte a conta.",
            409,
        )
    return "direct" if tiktok_account.can_direct_post(db, post.account_id) else "draft"


def cover_timestamp_ms(post: ScheduledPost) -> int:
    """Momento do vídeo que vira a capa (e a imagem da grade do perfil): o meio da capa de abertura
    (Fase C-3), quando o corte tem uma; senão, 1 s."""
    if post.animation_id:  # Studio: a abertura do episódio (título) aparece em 1 s
        return 1000
    intro = float(((post.clip.cover_json if post.clip else None) or {}).get("intro_seconds") or 0)
    return int(intro * 500) if intro > 0 else 1000


def direct_post_info(post: ScheduledPost, options: dict, creator: dict, *, audited: bool) -> dict:
    """post_info do TikTok, respeitando o que a conta permite agora (regras do Content Posting API)."""
    allowed = creator.get("privacy_level_options") or []
    privacy = options.get("privacy_level") or "SELF_ONLY"
    if not audited:
        privacy = "SELF_ONLY"  # app sem auditoria: o TikTok só aceita posts privados
    if allowed and privacy not in allowed:
        raise AppError(
            "privacy_not_allowed",
            f"Sua conta não permite postar como “{PRIVACY_LABELS.get(privacy, privacy)}” agora.",
            409,
        )
    limit = creator.get("max_video_post_duration_sec")
    duration = _duration(post)
    if limit and duration and duration > float(limit):
        raise AppError(
            "too_long",
            f"O TikTok aceita até {int(limit)} s nesta conta; o vídeo tem {round(duration)} s.",
            409,
        )
    brand_content = bool(options.get("brand_content"))
    if brand_content and privacy == "SELF_ONLY":
        raise AppError("brand_private", "Conteúdo de marca não pode ser postado como “Só eu”.", 409)
    return {
        "title": full_caption(post)[:CAPTION_MAX],
        "privacy_level": privacy,
        "disable_comment": bool(creator.get("comment_disabled")) or not options.get("allow_comment", True),
        "disable_duet": bool(creator.get("duet_disabled")) or not options.get("allow_duet", False),
        "disable_stitch": bool(creator.get("stitch_disabled")) or not options.get("allow_stitch", False),
        "video_cover_timestamp_ms": cover_timestamp_ms(post),
        "brand_content_toggle": brand_content,
        "brand_organic_toggle": bool(options.get("brand_organic")),
    }


PRIVATE_ACCOUNT_HINT = (
    "O TikTok só aceita post direto de apps ainda não auditados em CONTA PRIVADA, e a sua está pública. "
    "O vídeo foi para os rascunhos do app do TikTok (finalize por lá). Para postar direto: no TikTok, "
    'Perfil > ☰ > Configurações e privacidade > Privacidade > ative "Conta privada" (até a auditoria).'
)


def is_private_account_block(exc: Exception) -> bool:
    code = str(getattr(exc, "code", "") or "")
    message = str(getattr(exc, "message", "") or exc)
    return (
        code == "unaudited_client_can_only_post_to_private_accounts"
        or "content-sharing-guidelines" in message
    )


def _video_file(db: Session, post: ScheduledPost, rendering):  # noqa: ANN001, ANN202
    if post.animation_id:
        from app.services.studio import jobs as studio_jobs  # noqa: PLC0415

        return studio_jobs.video_file(db, post.animation_id)[0]
    return rendering.clip_file(db, post.clip_id, "video")[0]


def deliver(db: Session, post: ScheduledPost, now: datetime | None = None) -> None:
    from app.providers.publishing.tiktok import TikTokError  # noqa: PLC0415
    from app.services import rendering  # noqa: PLC0415
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    now = now or utcnow()
    if repeats.hold_back(db, post):
        return
    post.status = "publishing"
    post.attempts += 1
    db.commit()
    mode = "draft"
    try:
        post.account_id = _acct(db, post.account_id) or None  # fixa a conta usada neste envio
        prefs = get_preferences(db)
        mode = resolve_delivery(db, post, prefs)
        video = _video_file(db, post, rendering)
        token = tiktok_account.access_token(db, post.account_id)
        client = tiktok_account.client_factory()
        if mode == "direct":
            creator = tiktok_account.creator_info(db, fresh=True, account=post.account_id)
            options = effective_options(post, prefs)
            info = direct_post_info(post, options, creator, audited=tiktok_account.audited())
            try:
                publish_id = client.direct_post(token, video, info)
            except TikTokError as exc:
                if not is_private_account_block(exc):
                    raise
                # App sem auditoria + conta pública: o TikTok recusa o post direto. Para o vídeo não
                # se perder, ele vai para os rascunhos (o usuário finaliza no app) e o aviso explica.
                publish_id = client.upload_draft(token, video)
                post.status = "sent"
                post.mode = "draft"
                post.external_id = publish_id
                post.done_at = now
                post.last_error = PRIVATE_ACCOUNT_HINT
                db.commit()
                return
            post.post_options_json = {
                **(post.post_options_json or {}),
                "privacy_level": info["privacy_level"],
                "username": creator.get("creator_username"),
            }
        else:
            publish_id = client.upload_draft(token, video)
    except (TikTokError, AppError, OSError) as exc:
        message = getattr(exc, "message", None) or str(exc)
        logger.warning("Envio ao TikTok falhou (%s): %s", getattr(exc, "code", type(exc).__name__), message)
        post.last_error = f"Envio ao TikTok falhou: {message}"
        if post.attempts < MAX_ATTEMPTS and not isinstance(exc, AppError):
            post.status = "scheduled"
            post.scheduled_at = now + timedelta(minutes=RETRY_MINUTES * post.attempts)
        else:
            post.status = "due"  # sem envio automático: o usuário posta à mão
            post.due_at = now
        db.commit()
        return
    post.status = "sent"
    post.mode = mode
    post.external_id = publish_id
    post.done_at = now
    post.last_error = None
    db.commit()


def poll_sent(db: Session) -> int:
    """Enviados: o TikTok informa quando o post saiu (rascunho finalizado ou post direto) ou se falhou."""
    from app.providers.publishing.tiktok import TikTokError  # noqa: PLC0415
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    if not tiktok_account.is_connected(db):
        return 0
    since = utcnow() - timedelta(days=STATUS_POLL_DAYS)
    posts = (
        db.scalars(
            select(ScheduledPost).where(
                ScheduledPost.status == "sent",
                ScheduledPost.external_id.is_not(None),
                ScheduledPost.done_at >= since,
            )
        )
        .unique()
        .all()
    )
    changed = 0
    for post in list(posts)[:4]:
        try:
            token = tiktok_account.access_token(db, post.account_id)
            data = tiktok_account.client_factory().status(token, post.external_id)
        except TikTokError:
            continue
        state = data.get("status")
        if state == "PUBLISH_COMPLETE":
            post.status = "published"
            post.done_at = utcnow()
            ids = data.get("publicaly_available_post_id") or data.get("publicly_available_post_id") or []
            user = (post.post_options_json or {}).get("username")
            if ids and user:
                post.post_url = f"https://www.tiktok.com/@{user}/video/{ids[0]}"
            changed += 1
        elif state == "FAILED":
            post.status = "failed"
            post.last_error = f"O TikTok recusou o vídeo: {data.get('fail_reason') or 'motivo não informado'}"
            changed += 1
    if changed:
        db.commit()
    return changed


def send_now(db: Session, post_id: str) -> ScheduledPost:
    """Envia já (rascunho ou post direto; o agendador manda em até 30 s)."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    post = _get_post(db, post_id)
    if post.platform == kwai.PLATFORM:
        raise AppError(
            "kwai_manual", "No Kwai a postagem é feita por você: use o vídeo e a legenda prontos.", 409
        )
    if post.platform == youtube_posts.PLATFORM:
        return youtube_posts.send_now(db, post)
    if post.status in ("scheduled", "due", "failed", buffer.QUEUED):
        repeats.refuse(db, repeats.ahead(db, post))
    via_buffer = send_via(db, post) == buffer.MODE
    if not via_buffer and not tiktok_account.is_connected(db, post.account_id):
        raise AppError(
            "tiktok_not_connected", "Conecte a conta do TikTok deste post (ou escolha outra) primeiro.", 409
        )
    if post.status == "pending":
        raise AppError("not_approved", "Aprove o vídeo antes de enviar.", 409)
    if post.status not in ("scheduled", "due", "failed", buffer.QUEUED):
        raise AppError("not_editable", "Esse agendamento já foi enviado.", 409)
    if buffer.holds(post):
        leave_buffer(db, post)
    elif via_buffer:
        buffer.clear(post)  # zera as tentativas anteriores
    post.status = "scheduled"
    post.scheduled_at = utcnow()
    post.attempts = 0
    post.last_error = None
    post.due_at = None
    db.commit()
    return post
