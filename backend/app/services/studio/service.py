"""Studio IA — Fase 0.7A: projeto, fontes, roteiro, aprovação e storyboard.

Fluxo: criar (notícia, vídeo, link, texto ou tema) → fontes registradas → gerar roteiro →
editar → aprovar → storyboard (cenas editáveis). Render/narração/arte entram na Fase 0.7B.
Nenhuma etapa paga roda: o custo estimado do modo local é zero e a geração paga fica desligada.
"""

from __future__ import annotations

import html
import logging
import re
from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.types import utcnow
from app.media.adapters import pick_adapter
from app.media.errors import SourceError
from app.media.url_safety import validate_public_url
from app.models.animations import AnimationProject, AnimationScene, SourceReference
from app.models.news import NewsArticle, NewsCluster
from app.models.trends import TrendingVideo
from app.services.news.text import fold
from app.services.studio import (
    brick,
    brick_studio,
    diorama,
    diorama_writer,
    jobs,
    novela_studio,
    novela_writer,
    scenery,
    tts,
    video_link,
)
from app.services.studio import cast as studio_cast
from app.services.studio import script as sc
from app.services.studio import story as st
from app.services.studio import storyboard as sb
from app.services.studio.catalog import (
    BRICK_STYLE,
    CHARACTERS,
    DIORAMA_STYLE,
    DURATIONS,
    FRUIT_STYLE,
    LAYOUTS,
    OBJECTIVES,
    PROPS,
    SENSITIVE_MARKERS,
    STYLES,
    TONES,
    TRANSITIONS,
    WORLD_CASTS,
)
from app.studio_art import looks

logger = logging.getLogger(__name__)

INPUT_TYPES = ("news_cluster", "trending_video", "url", "text", "topic", "video_link")
MAX_SOURCES = 6
_META = re.compile(r"<meta\s+[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r'(\w[\w:-]*)\s*=\s*"([^"]*)"|(\w[\w:-]*)\s*=\s*\'([^\']*)\'', re.IGNORECASE)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

# Substituíveis nos testes.
http_transport: httpx.BaseTransport | None = None
url_validator = validate_public_url


def options() -> dict:
    s = get_settings()
    return {
        "objectives": [{"value": k, "label": v} for k, v in OBJECTIVES.items()],
        "tones": [{"value": k, "label": v} for k, v in TONES.items()],
        "styles": [{"value": k, "label": v["label"], "available": v["available"]} for k, v in STYLES.items()],
        "durations": list(DURATIONS),
        "aspect_ratios": ["9:16", "1:1", "16:9"],
        "layouts": [{"value": k, "label": v} for k, v in LAYOUTS.items()],
        # ``world``: só aparece no seletor da cena quando o projeto está naquele mundo (None = moderno).
        "characters": [
            {"value": k, "label": v["label"], "world": v.get("world")} for k, v in CHARACTERS.items()
        ],
        "props": [{"value": k, "label": v["label"], "world": v.get("world")} for k, v in PROPS.items()],
        "world_casts": {
            k: {"characters": list(v["characters"]), "props": list(v["props"])}
            for k, v in WORLD_CASTS.items()
        },
        "transitions": list(TRANSITIONS),
        "script_provider": s.script_provider if s.gemini_api_key.get_secret_value() else "template",
        "gemini_configured": bool(s.gemini_api_key.get_secret_value()),
        "paid_generation_enabled": s.animation_allow_paid_generation,
        "require_script_approval": s.animation_require_script_approval,
        "max_duration_seconds": s.animation_max_duration_seconds,
        **jobs.render_options(),
        "voice": tts.voice_status(),
        "story": st.story_options(),
        "looks": looks.options(),
        "diorama": diorama_writer.options(),
        "brick": brick_studio.options(),
        "novela": novela_studio.options(),
    }


# --------------------------------------------------------------------------- fontes
def _fetch_url_metadata(url: str) -> dict:
    """Só metadados públicos da página (título, descrição, site) — nunca o texto integral."""
    current = url_validator(url)
    with httpx.Client(
        transport=http_transport,
        timeout=15,
        follow_redirects=False,
        headers={"User-Agent": "AutoClipsAI/0.1"},
    ) as client:
        for _ in range(4):
            with client.stream("GET", current) as res:
                if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("Location"):
                    current = url_validator(urljoin(current, res.headers["Location"]))
                    continue
                if res.status_code != 200:
                    raise AppError("url_unavailable", f"A página respondeu HTTP {res.status_code}.", 422)
                if "html" not in res.headers.get("Content-Type", "").lower():
                    raise AppError("not_html", "O link não aponta para uma página (HTML).", 422)
                body = b""
                for chunk in res.iter_bytes():
                    body += chunk
                    if len(body) > 1_000_000:
                        break
                text = body.decode(res.encoding or "utf-8", errors="replace")
                break
        else:
            raise AppError("too_many_redirects", "O link redireciona vezes demais.", 422)
    meta: dict[str, str] = {}
    for tag in _META.findall(text[:300_000]):
        attrs = {(m[0] or m[2]).lower(): (m[1] or m[3]) for m in _ATTR.findall(tag)}
        key = attrs.get("property") or attrs.get("name")
        if key and "content" in attrs:
            meta[key.lower()] = html.unescape(attrs["content"]).strip()
    title = meta.get("og:title") or (html.unescape(t.group(1)).strip() if (t := _TITLE.search(text)) else "")
    if not title:
        raise AppError("no_metadata", "Não foi possível ler o título dessa página.", 422)
    return {
        "url": current,
        "title": " ".join(title.split())[:300],
        "description": (meta.get("og:description") or meta.get("description") or "")[:300] or None,
        "site": meta.get("og:site_name"),
    }


def _sources_for(
    db: Session,
    input_type: str,
    *,
    cluster_id: str | None,
    video_id: str | None,
    url: str | None,
    text: str | None,
    data: dict | None = None,
) -> tuple[str, list[dict], dict]:
    """Devolve (título sugerido, fontes, extras do projeto)."""
    if input_type == "news_cluster":
        cluster = db.scalar(
            select(NewsCluster)
            .where(NewsCluster.id == cluster_id)
            .options(selectinload(NewsCluster.articles))
        )
        if cluster is None or not cluster.articles:
            raise AppError("not_found", "Assunto de notícia não encontrado.", 404)
        seen_hash: set[str] = set()
        seen_pub: set[str] = set()
        sources = []
        for a in sorted(cluster.articles, key=lambda x: x.published_at or x.discovered_at):
            if (a.content_hash and a.content_hash in seen_hash) or a.publisher_name in seen_pub:
                continue  # republicação / mesmo veículo: não conta como fonte nova
            seen_hash.add(a.content_hash or a.id)
            seen_pub.add(a.publisher_name)
            sources.append(_article_source(a))
        # A manchete representativa vai primeiro.
        sources.sort(key=lambda s: s["title"] != cluster.canonical_topic)
        return cluster.canonical_topic, sources[:MAX_SOURCES], {"verification": cluster.verification_status}
    if input_type == "trending_video":
        video = db.get(TrendingVideo, video_id)
        if video is None:
            raise AppError("not_found", "Vídeo não encontrado no Radar.", 404)
        views = (video.available_metrics_json or {}).get("views")
        return (
            video.title,
            [
                {
                    "kind": "trending_video",
                    "url": video.canonical_url,
                    "publisher": video.creator_name,
                    "title": video.title,
                    "published_at": video.published_at,
                    "excerpt": None,
                    "metadata": {"views": views, "platform_video_id": video.platform_video_id},
                }
            ],
            {},
        )
    if input_type == "video_link":  # Fase H-2: o download e a análise acontecem no job
        url = (url or "").strip()
        if not url:
            raise AppError("missing_url", "Informe o link do vídeo.", 422)
        try:
            adapter = pick_adapter(url)  # YouTube & cia. (yt-dlp) ou link direto de arquivo
        except SourceError as exc:
            raise AppError(exc.code, exc.message, 422) from exc
        if adapter.name == "ytdlp" and not get_settings().source_ytdlp_enabled:
            raise AppError(
                "link_download_disabled",
                "Baixar vídeos por link de plataforma está desligado (SOURCE_YTDLP_ENABLED).",
                422,
            )
        mode = (data or {}).get("video_mode") or "retell"
        return (
            "Vídeo: história a partir do link",
            [
                {
                    "kind": "url",
                    "url": url,
                    "publisher": "Vídeo de origem",
                    "title": "Link de vídeo",
                    "published_at": None,
                    "excerpt": None,
                    "metadata": {"video_mode": mode},
                }
            ],
            {"video_mode": mode},
        )
    if input_type == "url":
        if not url:
            raise AppError("missing_url", "Informe o link.", 422)
        try:
            meta = _fetch_url_metadata(url)
        except SourceError as exc:
            raise AppError(exc.code, exc.message, 422) from exc
        except httpx.HTTPError as exc:
            raise AppError("url_unavailable", "Não foi possível acessar o link.", 422) from exc
        return (
            meta["title"],
            [
                {
                    "kind": "url",
                    "url": meta["url"],
                    "publisher": meta["site"],
                    "title": meta["title"],
                    "published_at": None,
                    "excerpt": meta["description"],
                    "metadata": {},
                }
            ],
            {},
        )
    text = (text or "").strip()
    if not text:
        raise AppError("missing_text", "Escreva o tema ou o texto do vídeo.", 422)
    title = " ".join(text.split())[:80]
    return (
        title,
        [
            {
                "kind": "user_text",
                "url": None,
                "publisher": "Texto do usuário",
                "title": title,
                "published_at": None,
                "excerpt": text[:5000],
                "metadata": {},
            }
        ],
        {},
    )


def _article_source(a: NewsArticle) -> dict:
    return {
        "kind": "news_article",
        "url": a.canonical_url,
        "publisher": a.publisher_name,
        "title": a.title,
        "published_at": a.published_at,
        "excerpt": None,  # só a manchete: o texto do veículo não é copiado
        "metadata": {"article_id": a.id},
    }


def _is_sensitive(*texts: str | None) -> bool:
    joined = " " + fold(" ".join(t or "" for t in texts)) + " "
    return any(m in joined for m in SENSITIVE_MARKERS)


def create_project(db: Session, data: dict) -> AnimationProject:
    s = get_settings()
    input_type = data["input_type"]
    if input_type not in INPUT_TYPES:
        raise AppError("invalid_input", "Tipo de origem inválido.", 422)
    if not data.get("rights_confirmed"):
        raise AppError(
            "rights_required", "Confirme que pode usar esse conteúdo e que vai revisar o roteiro.", 422
        )
    style = data.get("visual_style") or s.animation_default_style
    if not STYLES.get(style, {}).get("available"):
        raise AppError("style_unavailable", "Esse estilo ainda não tem renderizador disponível.", 422)
    duration = int(data.get("target_duration_seconds") or 45)
    if not 15 <= duration <= s.animation_max_duration_seconds:
        raise AppError("invalid_duration", f"Duração entre 15 e {s.animation_max_duration_seconds} s.", 422)
    if style in (BRICK_STYLE, FRUIT_STYLE):
        studio, name = (
            (brick_studio, "Boneco 3D") if style == BRICK_STYLE else (novela_studio, "Frutas realistas")
        )
        low, high = studio.MIN_SECONDS, studio.MAX_SECONDS
        if not low <= duration <= high:
            raise AppError("invalid_duration", f"No estilo {name}, a duração vai de {low} a {high} s.", 422)
        if input_type == "news_cluster":  # o estilo inventa: não pode misturar ficção com notícia real
            raise AppError(
                "style_is_fiction",
                f"O estilo {name} cria histórias de ficção. Para notícias, use outro estilo.",
                422,
            )

    title, sources, extras = _sources_for(
        db,
        input_type,
        cluster_id=data.get("news_cluster_id"),
        video_id=data.get("trending_video_id"),
        url=data.get("url"),
        text=data.get("text"),
        data=data,
    )
    project = AnimationProject(
        title=(data.get("title") or title)[:300],
        input_type=input_type,
        news_cluster_id=data.get("news_cluster_id") if input_type == "news_cluster" else None,
        trending_video_id=data.get("trending_video_id") if input_type == "trending_video" else None,
        brief_text=(data.get("text") or "")[:5000] or None,
        objective="story"
        if input_type == "video_link" or style in (DIORAMA_STYLE, BRICK_STYLE, FRUIT_STYLE)
        else (data.get("objective") or "explain"),
        visual_style=style,
        aspect_ratio=data.get("aspect_ratio") or "9:16",
        target_duration_seconds=duration,
        tone=data.get("tone") or "informativo",
        rights_confirmed=True,
        sensitive=_is_sensitive(title, *(x["title"] for x in sources)),
        budget_limit_usd=s.animation_default_budget_usd,
        estimated_cost_usd=0,
        actual_cost_usd=0,
        status="draft",
        style_guide_json={
            "name": "Cartoon 2D AutoClips",
            "palette": {
                "background": "#1E2A4A",
                "accent": "#FFD23F",
                "outline": "#1B1B1B",
                "text": "#FFFFFF",
            },
            "stroke": "contorno escuro grosso, cores chapadas, sombra elíptica no chão",
            "characters": "personagens arredondados e simpáticos, expressões simples",
            "font": "Poppins Black / ExtraBold",
            "motion": "entradas com 'pop', leve flutuação, transições rápidas",
            **({"verification": extras["verification"]} if extras.get("verification") else {}),
        },
        input_data_json=(
            {"video_url": sources[0]["url"], "video_mode": extras["video_mode"]}
            if input_type == "video_link"
            else {}
        ),
    )
    if style == DIORAMA_STYLE:
        project.render_settings_json = jobs.diorama_settings()
    elif style in (BRICK_STYLE, FRUIT_STYLE):
        project.render_settings_json = {"music_volume": "medium"}
    for i, src in enumerate(sources):
        project.sources.append(
            SourceReference(
                position=i,
                kind=src["kind"],
                url=src["url"],
                publisher=src["publisher"],
                title=src["title"],
                published_at=src["published_at"],
                excerpt=src["excerpt"],
                metadata_json=src["metadata"],
            )
        )
    db.add(project)
    db.commit()
    if input_type == "video_link":  # já começa a baixar e analisar
        video_link.start(db, project.id)
    return project


# --------------------------------------------------------------------------- roteiro
def get_project(db: Session, project_id: str) -> AnimationProject:
    p = db.scalar(
        select(AnimationProject)
        .where(AnimationProject.id == project_id)
        .options(selectinload(AnimationProject.sources), selectinload(AnimationProject.scenes))
    )
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    return p


def _infos(p: AnimationProject) -> list[sc.SourceInfo]:
    return [
        sc.SourceInfo(s.id, s.kind, s.title, s.publisher, s.url, s.published_at, s.excerpt, s.metadata_json)
        for s in p.sources
    ]


def _clear_storyboard(db: Session, p: AnimationProject) -> None:
    for scene in list(p.scenes):
        db.delete(scene)
    p.scenes.clear()


def _has_real_text(p: AnimationProject) -> bool:
    """O usuário escreveu conteúdo em frases, além do tema?"""
    text = " ".join((p.brief_text or "").split())
    marks = text.count(".") + text.count("?") + text.count("!")
    return len(text) > len(p.title or "") + 40 and marks >= 2


def is_story(p: AnimationProject) -> bool:
    return (p.script_json or {}).get("kind") == "story" or p.objective == "story"


def _story_script(
    story: dict, provider: str, title: str, notes: list[str], analysis: dict | None = None
) -> dict:
    return sc.finalize(
        {
            "kind": "story",
            "title": title[:150],
            "story": story,
            "analysis": analysis,
            "blocks": [],
            "notes": notes,
        },
        provider,
    )


def _ai_ready() -> bool:
    s = get_settings()
    return s.script_provider == "gemini" and bool(s.gemini_api_key.get_secret_value())


def diorama_script_json(result: dict, title: str) -> dict:
    """Monta o ``script_json`` da maquete a partir do que o roteirista devolveu."""
    return sc.finalize(
        {
            "kind": "diorama",
            "title": ((result["improved"] or {}).get("title") or title)[:150],
            "diorama": result["script"],
            "improved": result["improved"],
            "blocks": [],
            "notes": [],
        },
        result["provider"],
        result["notes"],
    )


def apply_diorama(db: Session, p: AnimationProject, result: dict) -> None:
    """Guarda o roteiro novo, o título (se a pessoa não escolheu um) e a trilha que combina."""
    improved = result["improved"]
    auto_title = " ".join((p.brief_text or "").split())[:80]
    known = (p.script_json or {}).get("title")
    if improved and (p.title in (auto_title, known) or p.input_type in ("video_link", "url")):
        p.title = improved["title"]
    if improved and p.rendered_at is None:
        p.render_settings_json = {**(p.render_settings_json or {}), "music": improved["music"]}
    p.script_json = diorama_script_json(result, p.title)
    p.script_approved_at = None
    _clear_storyboard(db, p)
    p.status = "script_ready"


def generate_diorama(db: Session, p: AnimationProject) -> AnimationProject:
    """Maquete 3D: a IA sempre melhora a história enviada e cria o ambiente dela."""
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para mudar a história.", 409)
    text = p.brief_text or "\n".join(f"{s.title}. {s.excerpt or ''}" for s in p.sources)
    if p.input_type == "video_link":
        text = video_link.saved_premise(p) or text
    result = diorama_writer.compose(
        title=p.title,
        text=text,
        tone=p.tone,
        target_seconds=p.target_duration_seconds,
        use_ai=_ai_ready(),
        transport=http_transport,
    )
    apply_diorama(db, p, result)
    db.commit()
    return p


def save_diorama(db: Session, project_id: str, script: dict) -> AnimationProject:
    """Edição da pessoa: valida, desfaz a aprovação e atualiza as prévias."""
    p = get_project(db, project_id)
    if not is_diorama(p):
        raise AppError("not_diorama", "Este projeto não é uma maquete 3D.", 409)
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para mudar a história.", 409)
    p.script_json = {
        **p.script_json,
        "diorama": diorama.normalize(script),
        "edited_at": utcnow().isoformat(),
    }
    p.script_approved_at = None
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    return p


def redraw_member(db: Session, project_id: str, key: str, wish: str) -> AnimationProject:
    """Pede à IA outro visual para um personagem da maquete."""
    p = get_project(db, project_id)
    if not is_diorama(p):
        raise AppError("not_diorama", "Este projeto não é uma maquete 3D.", 409)
    if not _ai_ready():
        raise AppError("ai_not_configured", "Configure a chave do Gemini para criar personagens.", 409)
    script = diorama.normalize(p.script_json["diorama"])
    member = next((c for c in script["cast"] if c["id"] == key), None)
    if member is None:
        raise AppError("not_found", "Personagem não encontrado.", 404)
    context = (p.script_json.get("improved") or {}).get("story") or p.brief_text or p.title
    try:
        new = diorama_writer.redraw(member, wish, context, transport=http_transport)
    except Exception as exc:  # noqa: BLE001 - cota, rede ou JSON inválido: o personagem atual fica
        logger.warning("Personagem da maquete com Gemini falhou: %s", type(exc).__name__)
        raise AppError(
            "ai_unavailable", "A IA não respondeu agora. Tente de novo em instantes.", 503
        ) from exc
    db.refresh(p)  # a pessoa pode ter salvado cenas enquanto a IA desenhava
    script = diorama.normalize(p.script_json["diorama"])
    script["cast"] = [new if c["id"] == key else c for c in script["cast"]]
    return save_diorama(db, project_id, script)


def redraw_diorama_place(db: Session, project_id: str, key: str, wish: str) -> AnimationProject:
    """Pede à IA outro desenho para um lugar (``key`` = 1, 2...) ou para a ``paisagem``."""
    p = get_project(db, project_id)
    if not is_diorama(p):
        raise AppError("not_diorama", "Este projeto não é uma maquete 3D.", 409)
    if not _ai_ready():
        raise AppError("ai_not_configured", "Configure a chave do Gemini para criar lugares.", 409)

    def target(script: dict) -> dict:
        """Onde o desenho novo entra: a cena do lugar, ou o próprio roteiro (paisagem)."""
        if key == "paisagem":
            return script
        plots = [s for s in script["scenes"] if s["type"] == "pedaco"]
        if not key.isdecimal() or not 1 <= int(key) <= len(plots):
            raise AppError("not_found", "Lugar não encontrado.", 404)
        return plots[int(key) - 1]

    script = diorama.normalize(p.script_json["diorama"])
    name = target(script).get("name")
    context = (p.script_json.get("improved") or {}).get("story") or p.brief_text or p.title
    try:
        new = diorama_writer.redraw_place(script, key, wish, context, transport=http_transport)
    except Exception as exc:  # noqa: BLE001 - cota, rede ou JSON inválido: o lugar atual fica
        logger.warning("Lugar da maquete com Gemini falhou: %s", type(exc).__name__)
        raise AppError(
            "ai_unavailable", "A IA não respondeu agora. Tente de novo em instantes.", 503
        ) from exc
    db.refresh(p)  # a pessoa pode ter salvado cenas enquanto a IA desenhava
    script = diorama.normalize(p.script_json["diorama"])
    place = target(script)
    if place.get("name") != name:
        raise AppError("changed", "O roteiro mudou enquanto a IA desenhava. Tente de novo.", 409)
    place.update(new)
    return save_diorama(db, project_id, script)


def is_diorama(p: AnimationProject) -> bool:
    return (p.script_json or {}).get("kind") == "diorama"


def generate_story(db: Session, p: AnimationProject) -> AnimationProject:
    """Modo história: episódio pela IA (se ligada) ou o esqueleto local a partir da premissa."""
    previous = (p.style_guide_json or {}).get("previous_story")
    number = int(((previous or {}).get("episode") or {}).get("number") or 0) + 1
    premise = p.brief_text or ""
    if previous:
        premise = f"{premise}\n\n{st.next_episode_premise(previous)}".strip()
    notes: list[str] = []
    story = None
    analysis = None
    provider = "template"
    if _ai_ready():
        try:
            story, analysis, notes = st.write_story(
                title=p.title,
                premise=premise,
                tone=p.tone,
                target_seconds=p.target_duration_seconds,
                episode_number=number,
                transport=http_transport,
            )
            provider = "gemini"
        except Exception as exc:  # cota, rede, JSON inválido, história fora do catálogo...
            logger.warning("História com Gemini falhou: %s", type(exc).__name__)
            notes.append("A IA não respondeu como esperado: a premissa virou a narração da 1ª cena.")
    if story is None:
        story = st.template_story(p.title, p.brief_text)
        if previous:  # continuação sem IA: mesmo elenco, mesma série, próximo número
            story = {
                **story,
                "series": previous.get("series") or story["series"],
                "cast": previous.get("cast") or story["cast"],
                "narrator_voice": previous.get("narrator_voice") or story["narrator_voice"],
                "episode": {**story["episode"], "number": number},
            }
        notes.append(
            "Escreva as falas dos personagens no editor (ou configure o Gemini para gerar a história)."
        )
    p.script_json = _story_script(st.normalize_story(story), provider, p.title, notes, analysis)
    p.script_approved_at = None
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    scenery.request_scenery(p)  # os lugares começam a ser desenhados em segundo plano
    return p


def save_story(db: Session, project_id: str, story: dict, title: str | None) -> AnimationProject:
    p = get_project(db, project_id)
    if not is_story(p):
        raise AppError("not_story", "Este projeto não está no modo história.", 409)
    clean = st.normalize_story(story)
    old = p.script_json or {}
    p.script_json = {
        **_story_script(
            clean,
            old.get("provider") or "user",
            title or old.get("title") or p.title,
            [],
            old.get("analysis"),
        ),
        "notes": old.get("notes") or [],
        "edited_at": utcnow().isoformat(),
    }
    p.script_approved_at = None  # editar exige nova aprovação
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    scenery.request_scenery(p)
    return p


def improve_story(db: Session, project_id: str) -> AnimationProject:
    """“Melhorar com IA”: amplia a história atual até a duração alvo, sem apagar as falas que já existem."""
    p = get_project(db, project_id)
    story = (p.script_json or {}).get("story")
    if not story:
        raise AppError("not_story", "Crie a história primeiro.", 409)
    if not _ai_ready():
        raise AppError(
            "ai_not_configured",
            "Configure GEMINI_API_KEY e SCRIPT_PROVIDER=gemini para melhorar com IA.",
            409,
        )
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para mudar a história.", 409)
    old = p.script_json or {}
    try:
        longer, model = st.expand_story(
            story,
            target_seconds=p.target_duration_seconds,
            tone=p.tone,
            analysis=old.get("analysis"),
            transport=http_transport,
        )
    except AppError:
        raise
    except Exception as exc:  # cota, rede, JSON inválido...
        logger.warning("Melhorar história falhou: %s", type(exc).__name__)
        raise AppError(
            "ai_unavailable", "A IA não respondeu agora (pode estar sobrecarregada). Tente de novo.", 503
        ) from exc
    if st.kept_ratio(story, longer) < 0.7:
        raise AppError(
            "ai_changed_too_much",
            "A IA reescreveu demais e apagaria suas falas; nada foi alterado. Tente de novo.",
            502,
        )
    before, after = st.story_seconds(story), st.story_seconds(longer)
    p.script_json = {
        **_story_script(longer, "gemini", old.get("title") or p.title, [], old.get("analysis")),
        "notes": [
            f"História melhorada com IA ({model}): de ~{before:.0f} s para ~{after:.0f} s. Revise as falas novas."
        ],
        "edited_at": utcnow().isoformat(),
    }
    p.script_approved_at = None
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    scenery.request_scenery(p)
    return p


def redraw_place(db: Session, project_id: str, place_id: str) -> AnimationProject:
    """“Gerar outro”: nova variação do desenho do lugar (a anterior continua guardada)."""
    p = get_project(db, project_id)
    story = scenery.story_of(p)
    places = [dict(x) for x in (story or {}).get("places") or []]
    place = next((x for x in places if x["id"] == place_id), None)
    if place is None:
        raise AppError("not_found", "Lugar não encontrado.", 404)
    if not scenery.ai_ready():
        raise AppError("ai_not_configured", "Configure GEMINI_API_KEY para desenhar os cenários.", 409)
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para trocar o cenário.", 409)
    place["variant"] = int(place.get("variant") or 0) + 1
    p.script_json = {
        **(p.script_json or {}),
        "story": {**story, "places": places},
        "edited_at": utcnow().isoformat(),  # o editor recarrega a história com a nova variação
    }
    for s in p.scenes:
        s.render_status = "pending"
    db.commit()
    scenery.request_scenery(p)
    return p


def draw_scenery(db: Session, project_id: str) -> AnimationProject:
    """Desenha os lugares que faltam (e tenta de novo os que falharam)."""
    p = get_project(db, project_id)
    if not scenery.ai_ready():
        raise AppError("ai_not_configured", "Configure GEMINI_API_KEY para desenhar os cenários.", 409)
    scenery.request_scenery(p, retry_failed=True)
    return p


def next_episode(db: Session, project_id: str) -> AnimationProject:
    """Novo projeto com o próximo episódio da série (mesmo elenco; a IA continua a trama)."""
    p = get_project(db, project_id)
    novela = (p.script_json or {}).get("novela") if novela_studio.is_novela(p) else None
    story = (p.script_json or {}).get("story")
    if not (story or novela):
        raise AppError("not_story", "Crie a história deste episódio primeiro.", 409)
    if novela:
        number, series = novela["part"] + 1, novela["title"]
    else:
        number = int((story.get("episode") or {}).get("number") or 1) + 1
        series = story.get("series") or p.title
    new = AnimationProject(
        title=f"{series} (parte {number})" if novela else f"{series} — Episódio {number}"[:300],
        input_type="text",
        brief_text=p.brief_text,
        objective="story",
        visual_style=p.visual_style,
        aspect_ratio=p.aspect_ratio,
        target_duration_seconds=p.target_duration_seconds,
        tone=p.tone,
        rights_confirmed=True,
        sensitive=p.sensitive,
        budget_limit_usd=p.budget_limit_usd,
        estimated_cost_usd=0,
        actual_cost_usd=0,
        status="draft",
        style_guide_json={**(p.style_guide_json or {}), "previous_story": story},
        render_settings_json=dict(p.render_settings_json or {}),
    )
    new.sources.append(
        SourceReference(
            position=0,
            kind="user_text",
            url=None,
            publisher="Texto do usuário",
            title=f"{series} (continuação)"[:300],
            published_at=None,
            excerpt=(p.brief_text or "")[:5000] or None,
            metadata_json={"previous_animation_id": p.id},
        )
    )
    if novela:
        return novela_studio.next_part(db, p, new)
    db.add(new)
    db.commit()
    return generate_story(db, get_project(db, new.id))


def generate_script(db: Session, project_id: str) -> AnimationProject:
    s = get_settings()
    p = get_project(db, project_id)
    if p.visual_style == DIORAMA_STYLE:
        return generate_diorama(db, p)
    if p.visual_style == BRICK_STYLE:
        return brick_studio.start(db, p)  # demora minutos: roda em segundo plano
    if p.visual_style == FRUIT_STYLE:
        return novela_studio.start(db, p)
    if p.objective == "story":
        return generate_story(db, p)
    infos = _infos(p)
    notes: list[str] = []
    script: dict | None = None
    provider = "template"
    if s.script_provider == "gemini" and s.gemini_api_key.get_secret_value():
        try:
            script = sc.gemini_script(
                title=p.title,
                objective=p.objective,
                tone=p.tone,
                target_seconds=p.target_duration_seconds,
                sources=infos,
                user_text=p.brief_text if p.input_type in ("text", "topic") else None,
                transport=http_transport,
                topic_only=p.input_type == "topic" and not _has_real_text(p),
            )
            provider = "gemini"
            model = script.pop("model", s.gemini_model)
            notes.append(f"Roteiro escrito com IA ({model}); confira cada afirmação.")
        except Exception as exc:  # cota, rede, JSON inválido...
            logger.warning("Roteiro com Gemini falhou: %s", type(exc).__name__)
            notes.append("A IA não respondeu como esperado: usado o roteiro local.")
    if script is None:
        if p.input_type == "news_cluster":
            script = sc.template_news(p.title, infos, (p.style_guide_json or {}).get("verification"))
        elif p.input_type == "trending_video":
            script = sc.template_video(p.title, infos)
        elif p.input_type == "url":
            src = infos[0]
            text = f"Segundo {src.publisher or 'a página'}: {src.title.rstrip('.')}."
            if src.excerpt:
                text += f" {src.excerpt.strip()}"
            script = sc.template_text(p.title, text, src.id, p.target_duration_seconds)
        else:
            script = sc.template_text(p.title, p.brief_text or "", infos[0].id, p.target_duration_seconds)
    p.script_json = sc.finalize(script, provider, notes)
    p.script_approved_at = None
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    return p


def save_script(db: Session, project_id: str, blocks: list[dict], title: str | None) -> AnimationProject:
    p = get_project(db, project_id)
    if not p.script_json:
        raise AppError("no_script", "Gere o roteiro primeiro.", 409)
    if p.script_json.get("kind") in ("story", "diorama", "brick", "novela"):
        raise AppError("is_story", "Este projeto é uma história: edite as falas no editor da história.", 409)
    valid_ids = {x.id for x in p.sources}
    clean = []
    for i, b in enumerate(blocks, start=1):
        if b.get("role") not in sc.ROLES:
            raise AppError("invalid_block", "Papel de bloco inválido.", 422)
        claims = []
        for c in b.get("claims") or []:
            ids = [x for x in c.get("source_reference_ids") or [] if x in valid_ids]
            claims.append(
                {
                    **c,
                    "source_reference_ids": ids,
                    "confidence": c.get("confidence")
                    if ids or c.get("confidence") == "user_provided"
                    else "unverified",
                }
            )
        narration = " ".join(str(b.get("narration") or "").split())
        clean.append(
            {
                "id": f"b{i}",
                "role": b["role"],
                "narration": narration,
                "on_screen_text": (b.get("on_screen_text") or None) and str(b["on_screen_text"])[:40],
                "estimated_seconds": sc.estimate_seconds(narration),
                "claims": claims,
                "uncertainty": b.get("uncertainty") or None,
            }
        )
    p.script_json = {
        **p.script_json,
        "blocks": clean,
        "edited_at": utcnow().isoformat(),
        "title": (title or p.script_json.get("title") or p.title)[:150],
    }
    p.script_approved_at = None  # editar exige nova aprovação
    _clear_storyboard(db, p)
    p.status = "script_ready"
    db.commit()
    return p


def approve_script(db: Session, project_id: str) -> AnimationProject:
    p = get_project(db, project_id)
    if not p.script_json:
        raise AppError("no_script", "Gere o roteiro primeiro.", 409)
    if brick_studio.is_brick(p) or novela_studio.is_novela(p):
        brick_studio.ensure_idle(p)
    problems = _script_problems(p)
    if problems:
        raise AppError("script_invalid", " ".join(problems), 422)
    p.script_approved_at = utcnow()
    db.commit()
    ready = is_diorama(p) or brick_studio.is_brick(p) or novela_studio.is_novela(p)
    return create_storyboard(db, project_id) if ready else p  # as cenas já estão no roteiro


# --------------------------------------------------------------------------- storyboard
def create_storyboard(db: Session, project_id: str) -> AnimationProject:
    p = get_project(db, project_id)
    if not p.script_json:
        raise AppError("no_script", "Gere o roteiro primeiro.", 409)
    if get_settings().animation_require_script_approval and p.script_approved_at is None:
        raise AppError("script_not_approved", "Aprove o roteiro antes de criar o storyboard.", 409)
    world = jobs.project_world(p)  # antes de limpar: em "auto", o mundo sai do roteiro
    _clear_storyboard(db, p)
    db.flush()
    if p.script_json.get("kind") == "story":
        built = sb.build_story_scenes(p.script_json["story"])  # cada cena já traz o lugar e a voz
    elif is_diorama(p):
        built = diorama.storyboard(p.script_json["diorama"])
    elif brick_studio.is_brick(p):
        built = brick.storyboard(p.script_json["brick"])
    elif novela_studio.is_novela(p):
        built = novela_studio.storyboard(p.script_json["novela"])
    else:
        built = sb.build_scenes(
            p.script_json,
            news_mode=p.input_type == "news_cluster",
            publishers=tuple(x.publisher for x in p.sources if x.publisher),
            world=world,
        )
    for i, s in enumerate(built):
        p.scenes.append(
            AnimationScene(
                scene_index=i,
                block_id=s["block_id"],
                duration_seconds=s["duration_seconds"],
                narration_text=s["narration_text"],
                visual_description=s["visual_description"],
                on_screen_text=s["on_screen_text"],
                transition=s["transition"],
                layout=s["layout"],
                asset_requirements_json=s["asset_requirements"],
                source_reference_ids_json=s["source_reference_ids"],
            )
        )
    p.status = "storyboard_ready"
    db.commit()
    return p


def update_scene(db: Session, project_id: str, scene_id: str, data: dict) -> AnimationProject:
    p = get_project(db, project_id)
    scene = next((x for x in p.scenes if x.id == scene_id), None)
    if scene is None:
        raise AppError("not_found", "Cena não encontrada.", 404)
    if is_diorama(p):
        raise AppError("is_diorama", "Edite as cenas da maquete no roteiro.", 409)
    if brick_studio.is_brick(p):
        raise AppError("is_brick", "Edite as falas e as câmeras na história.", 409)
    if novela_studio.is_novela(p):
        raise AppError("is_novela", "Edite as falas na história.", 409)
    if "layout" in data and data["layout"] is not None:
        if data["layout"] not in LAYOUTS:
            raise AppError("invalid_scene", "Layout inválido.", 422)
        scene.layout = data["layout"]
    if data.get("character") is not None or data.get("prop") is not None:
        current = {k.split(":")[0]: k.split(":")[1] for k in scene.asset_requirements_json if ":" in k}
        if data.get("character") is not None:
            if data["character"] not in CHARACTERS and not looks.valid_key(data["character"]):
                raise AppError("invalid_scene", "Personagem inválido.", 422)
            current["character"] = data["character"]
        if data.get("prop") is not None:
            if data["prop"] not in PROPS:
                raise AppError("invalid_scene", "Objeto inválido.", 422)
            current["prop"] = data["prop"]
        scene.asset_requirements_json = [f"{k}:{v}" for k, v in current.items()]
    for field in ("narration_text", "visual_description", "on_screen_text", "transition", "duration_seconds"):
        if data.get(field) is not None:
            value = data[field]
            if field == "duration_seconds" and not 1 <= float(value) <= 30:
                raise AppError("invalid_scene", "Duração da cena entre 1 e 30 s.", 422)
            if field == "transition" and value not in TRANSITIONS:
                raise AppError("invalid_scene", "Transição inválida.", 422)
            setattr(scene, field, value if field != "on_screen_text" else (str(value)[:40] or None))
    scene.render_status = "pending"  # cena alterada precisa ser renderizada de novo
    db.commit()
    return p


def estimate_cost(db: Session, project_id: str) -> dict:
    """``GenerationCostEstimator`` (spec §24.5). No modo local, nada é cobrado."""
    p = get_project(db, project_id)
    s = get_settings()
    scenes = len(p.scenes) or len((p.script_json or {}).get("blocks") or [])
    return {
        "mode": "local",
        "paid_generation_enabled": s.animation_allow_paid_generation,
        "items": [
            {
                "item": "Roteiro",
                "provider": "gemini"
                if (p.script_json or {}).get("provider") == "gemini"
                else "template local",
                "quantity": 1,
                "unit_cost_usd": 0.0,
                "note": "Camada gratuita da API do Gemini (dados podem ser usados pelo Google)"
                if (p.script_json or {}).get("provider") == "gemini"
                else None,
            },
            {
                "item": "Narração",
                "provider": "Piper (local)",
                "quantity": scenes,
                "unit_cost_usd": 0.0,
                "note": None,
            },
            {
                "item": "Ilustrações e animação",
                "provider": "renderizador local",
                "quantity": scenes,
                "unit_cost_usd": 0.0,
                "note": None,
            },
        ],
        "total_estimated_usd": 0.0,
        "budget_limit_usd": float(p.budget_limit_usd or 0),
        "requires_confirmation": False,
    }


# --------------------------------------------------------------------------- leitura
def _script_problems(p: AnimationProject) -> list[str]:
    script = p.script_json
    if not script:
        return []
    if script.get("kind") == "story":
        return st.validate_story(script.get("story") or {})
    if script.get("kind") in ("diorama", "brick", "novela"):
        return []  # nada inválido é salvo: ``diorama.normalize``, ``brick.spec.clean`` e ``novela_writer.clean``
    return sc.validate_script(script, target_seconds=p.target_duration_seconds)


def _script_warnings(p: AnimationProject) -> list[str]:
    script = p.script_json
    if not script:
        return []
    if script.get("kind") == "story":
        return st.story_warnings(script.get("story") or {}, target_seconds=p.target_duration_seconds)
    if script.get("kind") == "diorama":
        return diorama.warnings(script["diorama"], p.target_duration_seconds)
    if script.get("kind") == "brick":
        return brick_studio.warnings(script["brick"], p.target_duration_seconds)
    if script.get("kind") == "novela":
        return novela_writer.warnings(script["novela"], p.target_duration_seconds)
    return sc.script_warnings(script, target_seconds=p.target_duration_seconds)


def project_view(p: AnimationProject) -> dict:
    script = p.script_json
    boneco = brick_studio.is_brick(p)
    novela = novela_studio.is_novela(p)
    maquete = is_diorama(p) or boneco or novela
    if novela:
        script = {**script, "novela": novela_studio.view(p)}
    if boneco:
        script = {**{k: v for k, v in script.items() if k != "plan"}, "brick": brick_studio.view(p)}
    locations = []
    if not maquete and (jobs.project_world(p) or (script or {}).get("kind") == "story"):
        locations = jobs.scene_themes(p)
    scenes = [
        {
            "id": x.id,
            "scene_index": x.scene_index,
            "block_id": x.block_id,
            "duration_seconds": x.duration_seconds,
            "narration_text": x.narration_text,
            "visual_description": x.visual_description,
            "on_screen_text": x.on_screen_text,
            "transition": x.transition,
            "layout": x.layout,
            "asset_requirements": x.asset_requirements_json,
            "source_reference_ids": x.source_reference_ids_json,
            "asset_status": x.asset_status,
            "render_status": x.render_status,
            "location": jobs.location_label(locations[i]) if locations else None,
        }
        for i, x in enumerate(sorted(p.scenes, key=lambda s: s.scene_index))
    ]
    scene_dicts = [{**s, "narration_text": s["narration_text"]} for s in scenes]
    return {
        "id": p.id,
        "title": p.title,
        "input_type": p.input_type,
        "status": p.status,
        "objective": p.objective,
        "visual_style": p.visual_style,
        "aspect_ratio": p.aspect_ratio,
        "target_duration_seconds": p.target_duration_seconds,
        "tone": p.tone,
        "language": p.language,
        "sensitive": p.sensitive,
        "rights_confirmed": p.rights_confirmed,
        "news_cluster_id": p.news_cluster_id,
        "trending_video_id": p.trending_video_id,
        "brief_text": p.brief_text,
        "style_guide": p.style_guide_json,
        "sources": [
            {
                "id": s.id,
                "position": s.position,
                "kind": s.kind,
                "url": s.url,
                "publisher": s.publisher,
                "title": s.title,
                "published_at": s.published_at,
                "excerpt": s.excerpt,
            }
            for s in p.sources
        ],
        "script": script,
        "script_approved_at": p.script_approved_at,
        "script_problems": _script_problems(p),
        "script_warnings": _script_warnings(p),
        "story_seconds": st.story_seconds(script["story"])
        if script and script.get("kind") == "story"
        else None,
        "places": [
            {"id": pl["id"], "name": pl["name"], **scenery.place_status(pl)}
            for pl in (scenery.story_of(p) or {}).get("places") or []
        ],
        "cast": studio_cast.cast_view(p),
        "scenes": scenes,
        "scene_problems": sb.validate_scenes(scene_dicts, target_seconds=p.target_duration_seconds)
        if scenes and not maquete
        else [],
        "total_scene_seconds": round(sum(s["duration_seconds"] for s in scenes), 1),
        "render": jobs.render_view(p),
        "link": video_link.link_view(p),
        "creation": brick_studio.creation_view(p),
        "estimated_cost_usd": float(p.estimated_cost_usd or 0),
        "actual_cost_usd": float(p.actual_cost_usd or 0),
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def list_projects(db: Session, page: int, page_size: int) -> dict:
    rows = db.scalars(
        select(AnimationProject)
        .options(selectinload(AnimationProject.sources), selectinload(AnimationProject.scenes))
        .order_by(AnimationProject.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    total = db.query(AnimationProject).count()
    return {
        "items": [
            {
                "id": p.id,
                "title": p.title,
                "status": p.status,
                "input_type": p.input_type,
                "target_duration_seconds": p.target_duration_seconds,
                "scene_count": len(p.scenes),
                "source_count": len(p.sources),
                "script_approved": p.script_approved_at is not None,
                "sensitive": p.sensitive,
                "render_status": p.render_status,
                "has_video": bool(p.video_storage_key),
                "created_at": p.created_at,
            }
            for p in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def delete_project(db: Session, project_id: str) -> None:
    p = get_project(db, project_id)
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Cancele o render antes de excluir o projeto.", 409)
    from app.services.publishing.service import forget  # noqa: PLC0415

    forget(db, animation_id=p.id)  # o SQLite não faz cascata
    db.delete(p)
    db.commit()
    jobs.delete_files(project_id)
