"""Endpoints do Studio IA (spec §13 "Studio IA / animações").

Fase 0.7A: projeto, fontes, roteiro e storyboard. Fase 0.7B: prévia das cenas, render local do
vídeo (Piper + compositor + FFmpeg), cancelamento, player e download.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import create_limiter
from app.services.studio import brick_studio, cast, flow_robot, jobs, novela_studio, service, video_link

router = APIRouter(tags=["studio"])
DB = Annotated[Session, Depends(get_db)]


class AnimationCreate(BaseModel):
    input_type: Literal["news_cluster", "trending_video", "url", "text", "topic", "video_link"]
    news_cluster_id: str | None = None
    trending_video_id: str | None = None
    url: str | None = Field(default=None, max_length=2048)
    text: str | None = Field(default=None, max_length=10_000)
    title: str | None = Field(default=None, max_length=300)
    objective: Literal["explain", "summarize", "context", "story", "curiosity"] = "explain"
    visual_style: str | None = None
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = "9:16"
    target_duration_seconds: int = Field(default=45, ge=15, le=300)
    tone: Literal["informativo", "descontraido", "documental"] = "informativo"
    rights_confirmed: bool = False
    video_mode: Literal["retell", "inspired"] = "retell"  # link de vídeo: recontar ou inspirada


class ClaimIn(BaseModel):
    text: str = Field(max_length=500)
    source_reference_ids: list[str] = Field(default_factory=list, max_length=20)
    confidence: str | None = None


class BlockIn(BaseModel):
    role: Literal["hook", "context", "explanation", "impact", "closing"]
    narration: str = Field(default="", max_length=1500)
    on_screen_text: str | None = Field(default=None, max_length=40)
    claims: list[ClaimIn] = Field(default_factory=list, max_length=20)
    uncertainty: str | None = Field(default=None, max_length=300)


class ScriptIn(BaseModel):
    title: str | None = Field(default=None, max_length=150)
    blocks: list[BlockIn] = Field(min_length=1, max_length=12)


class SceneIn(BaseModel):
    narration_text: str | None = Field(default=None, max_length=600)
    visual_description: str | None = Field(default=None, max_length=600)
    on_screen_text: str | None = Field(default=None, max_length=40)
    transition: str | None = None
    duration_seconds: float | None = None
    layout: str | None = None
    character: str | None = None
    prop: str | None = None


@router.get("/animations/options")
def animation_options() -> dict:
    return service.options()


@router.post("/animations", status_code=status.HTTP_201_CREATED, dependencies=[Depends(create_limiter)])
def create_animation(db: DB, body: AnimationCreate) -> dict:
    project = service.create_project(db, body.model_dump())
    return service.project_view(service.get_project(db, project.id))


@router.get("/animations/music-preview")
def music_preview(music: Annotated[str, Query(max_length=300)]) -> FileResponse:
    """Trecho de ~12 s da trilha gerada pelo app, ou o arquivo da pasta de músicas do usuário."""
    path = jobs.music_preview_file(music)
    media = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-store"})


@router.get("/animations")
def list_animations(
    db: DB, page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20
) -> dict:
    return service.list_projects(db, page, page_size)


@router.get("/animations/{animation_id}")
def get_animation(db: DB, animation_id: str) -> dict:
    return service.project_view(service.get_project(db, animation_id))


@router.delete("/animations/{animation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_animation(db: DB, animation_id: str) -> Response:
    service.delete_project(db, animation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/animations/{animation_id}/script")
def generate_script(db: DB, animation_id: str) -> dict:
    return service.project_view(service.generate_script(db, animation_id))


@router.patch("/animations/{animation_id}/script")
def save_script(db: DB, animation_id: str, body: ScriptIn) -> dict:
    blocks = [b.model_dump() for b in body.blocks]
    return service.project_view(service.save_script(db, animation_id, blocks, body.title))


class StoryIn(BaseModel):
    title: str | None = Field(default=None, max_length=150)
    story: dict


@router.patch("/animations/{animation_id}/story")
def save_story(db: DB, animation_id: str, body: StoryIn) -> dict:
    """Modo história: salva elenco, cenas e falas (validados contra os catálogos)."""
    return service.project_view(service.save_story(db, animation_id, body.story, body.title))


class DioramaIn(BaseModel):
    diorama: dict


@router.patch("/animations/{animation_id}/diorama")
def save_diorama(db: DB, animation_id: str, body: DioramaIn) -> dict:
    """Maquete 3D: salva as cenas editadas (validadas; desfaz a aprovação)."""
    return service.project_view(service.save_diorama(db, animation_id, body.diorama))


@router.get("/animations/{animation_id}/diorama/scenes/{index}/preview")
def diorama_preview(db: DB, animation_id: str, index: int) -> FileResponse:
    """Quadro da cena da maquete, antes de gerar o vídeo."""
    path = jobs.diorama_preview_file(db, animation_id, index)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


class RedrawIn(BaseModel):
    wish: str = Field(default="", max_length=300)


@router.post("/animations/{animation_id}/diorama/cast/{key}")
def redraw_diorama_member(db: DB, animation_id: str, key: str, body: RedrawIn) -> dict:
    """Maquete 3D: a IA cria outro visual para o personagem (``wish`` = o que a pessoa quer)."""
    return service.project_view(service.redraw_member(db, animation_id, key, body.wish.strip()))


@router.get("/animations/{animation_id}/diorama/cast/{key}/preview")
def diorama_portrait(db: DB, animation_id: str, key: str) -> FileResponse:
    """Retrato animado do personagem."""
    path = jobs.diorama_portrait_file(db, animation_id, key)
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "no-store"})


@router.post("/animations/{animation_id}/diorama/places/{key}")
def redraw_diorama_place(db: DB, animation_id: str, key: str, body: RedrawIn) -> dict:
    """Maquete 3D: a IA cria outro desenho para o lugar (1, 2...) ou para a ``paisagem``."""
    return service.project_view(service.redraw_diorama_place(db, animation_id, key, body.wish.strip()))


@router.get("/animations/{animation_id}/diorama/places/{key}/preview")
def diorama_place_preview(db: DB, animation_id: str, key: str) -> FileResponse:
    """Volta de câmera animada em torno do lugar (ou do mapa inteiro, na ``paisagem``)."""
    path = jobs.diorama_place_file(db, animation_id, key)
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "no-store"})


class BrickLineIn(BaseModel):
    who: str = Field(max_length=60)
    text: str = Field(max_length=400)
    shots: list[dict] = Field(default_factory=list, max_length=8)
    pause: float = Field(default=0, ge=0, le=2.5)


class BrickIn(BaseModel):
    lines: list[BrickLineIn] = Field(max_length=60)
    voices: dict[str, str] = Field(default_factory=dict, max_length=10)


@router.patch("/animations/{animation_id}/brick")
def save_brick(db: DB, animation_id: str, body: BrickIn) -> dict:
    """Boneco 3D: salva falas, câmeras e vozes (desfaz a aprovação)."""
    lines = [q.model_dump() for q in body.lines]
    return service.project_view(brick_studio.save(db, animation_id, lines, body.voices))


@router.post("/animations/{animation_id}/brick/parts/{part}", status_code=status.HTTP_202_ACCEPTED)
def redo_brick_part(db: DB, animation_id: str, part: str, body: RedrawIn) -> dict:
    """Boneco 3D: a IA cria outra versão de uma parte (elenco, gigante, mundo, objetos ou planos)."""
    p = service.get_project(db, animation_id)
    return service.project_view(brick_studio.start(db, p, part, body.wish.strip()))


@router.post("/animations/{animation_id}/brick/cancel")
def cancel_brick(db: DB, animation_id: str) -> dict:
    return service.project_view(video_link.cancel(db, animation_id))


@router.get("/animations/{animation_id}/brick/shots/{index}/preview")
def brick_shot(db: DB, animation_id: str, index: int) -> FileResponse:
    """Quadro de um plano, antes de gerar o vídeo."""
    path = brick_studio.shot_file(db, animation_id, index)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/animations/{animation_id}/brick/cast/{key}/preview")
def brick_person(db: DB, animation_id: str, key: str) -> FileResponse:
    path = brick_studio.person_file(db, animation_id, key)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/animations/{animation_id}/brick/giant/preview")
def brick_giant(db: DB, animation_id: str) -> FileResponse:
    """O gigante de frente e de três quartos."""
    path = brick_studio.giant_file(db, animation_id)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class NovelaLineIn(BaseModel):
    who: str = Field(max_length=60)
    text: str = Field(max_length=160)


class NovelaSceneIn(BaseModel):
    source: int = Field(ge=0, le=20)
    lines: list[NovelaLineIn] = Field(min_length=1, max_length=2)
    mood: str | None = Field(default=None, max_length=20)
    context: str | None = Field(default=None, max_length=80)


class NovelaIn(BaseModel):
    scenes: list[NovelaSceneIn] = Field(min_length=1, max_length=9)


@router.patch("/animations/{animation_id}/novela")
def save_novela(db: DB, animation_id: str, body: NovelaIn) -> dict:
    """Frutas realistas: salva as falas (desfaz a aprovação). Só as cenas mudadas são geradas de novo."""
    return service.project_view(novela_studio.save(db, animation_id, body.model_dump()["scenes"]))


@router.post("/animations/{animation_id}/novela/images", status_code=status.HTTP_202_ACCEPTED)
def novela_images(db: DB, animation_id: str) -> dict:
    """Gera só as imagens no Google Flow, para conferir antes de gastar créditos."""
    p = service.get_project(db, animation_id)
    return service.project_view(novela_studio.start(db, p, novela_studio.IMAGES))


@router.post("/animations/{animation_id}/novela/scenes/{index}", status_code=status.HTTP_202_ACCEPTED)
def redo_novela_scene(db: DB, animation_id: str, index: int, body: RedrawIn) -> dict:
    """Outra versão de uma cena: com pedido, a IA reescreve; sem pedido, só muda a imagem e o clipe."""
    p = service.get_project(db, animation_id)
    return service.project_view(novela_studio.start(db, p, f"cena:{index}", body.wish.strip()))


@router.post("/animations/{animation_id}/novela/cancel")
def cancel_novela(db: DB, animation_id: str) -> dict:
    return service.project_view(video_link.cancel(db, animation_id))


@router.get("/animations/{animation_id}/novela/{kind}/{key}")
def novela_media(db: DB, animation_id: str, kind: Literal["image", "clip"], key: str) -> FileResponse:
    """Imagem (JPEG) ou clipe (MP4) de uma cena. A chave muda com o conteúdo: pode ficar em cache."""
    path = novela_studio.media_file(db, animation_id, kind, key)
    media = "image/jpeg" if kind == "image" else "video/mp4"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/studio/flow")
def flow_status() -> dict:
    """Conta do Google Flow: conectada ou não, créditos lidos na última vez e se a janela está aberta."""
    return flow_robot.status()


@router.post("/studio/flow/connect", status_code=status.HTTP_202_ACCEPTED)
def flow_connect() -> dict:
    """Abre a janela do Flow para a pessoa entrar na própria conta."""
    return novela_studio.connect()


class CastIn(BaseModel):
    look: dict | None = None
    redraw: bool = False
    description: str | None = Field(default=None, max_length=300)


@router.patch("/animations/{animation_id}/cast/{key}")
def update_cast_member(db: DB, animation_id: str, key: str, body: CastIn) -> dict:
    """Aparência do personagem: ``look`` (campos do editor), ``redraw`` (nova, pela IA) ou a descrição."""
    p = cast.update_member(
        db, animation_id, key, look=body.look, redraw=body.redraw, description=body.description
    )
    return service.project_view(p)


@router.get("/animations/{animation_id}/cast/{key}/preview")
def cast_preview(db: DB, animation_id: str, key: str, emotion: str = "neutral") -> FileResponse:
    """Prévia PNG do personagem (300 px de largura) com a expressão pedida."""
    path = cast.preview_file(db, animation_id, key, emotion)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/animations/{animation_id}/scenery", status_code=status.HTTP_202_ACCEPTED)
def draw_scenery(db: DB, animation_id: str) -> dict:
    """Desenha os lugares da história que ainda não têm desenho (em segundo plano)."""
    return service.project_view(service.draw_scenery(db, animation_id))


@router.post("/animations/{animation_id}/places/{place_id}/redraw", status_code=status.HTTP_202_ACCEPTED)
def redraw_place(db: DB, animation_id: str, place_id: str) -> dict:
    """Pede outro desenho para o lugar."""
    return service.project_view(service.redraw_place(db, animation_id, place_id))


@router.get("/animations/{animation_id}/places/{place_id}/preview")
def place_preview(db: DB, animation_id: str, place_id: str) -> FileResponse:
    """Prévia PNG (540×960) do desenho do lugar, de dia e com tempo bom."""
    path = jobs.place_preview_file(db, animation_id, place_id)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/animations/{animation_id}/story/improve")
def improve_story(db: DB, animation_id: str) -> dict:
    """Amplia e melhora a história com a IA, mantendo as falas que já existem."""
    return service.project_view(service.improve_story(db, animation_id))


@router.post(
    "/animations/{animation_id}/next-episode",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(create_limiter)],
)
def next_episode(db: DB, animation_id: str) -> dict:
    """Cria o próximo episódio da série (mesmo elenco; com IA, a trama continua)."""
    return service.project_view(service.next_episode(db, animation_id))


@router.post("/animations/{animation_id}/script/approve")
def approve_script(db: DB, animation_id: str) -> dict:
    return service.project_view(service.approve_script(db, animation_id))


@router.post("/animations/{animation_id}/storyboard")
def create_storyboard(db: DB, animation_id: str) -> dict:
    return service.project_view(service.create_storyboard(db, animation_id))


@router.patch("/animations/{animation_id}/scenes/{scene_id}")
def update_scene(db: DB, animation_id: str, scene_id: str, body: SceneIn) -> dict:
    return service.project_view(service.update_scene(db, animation_id, scene_id, body.model_dump()))


@router.post("/animations/{animation_id}/estimate-cost")
def estimate_cost(db: DB, animation_id: str) -> dict:
    return service.estimate_cost(db, animation_id)


class ThemeIn(BaseModel):
    theme: str = Field(max_length=30)


@router.put("/animations/{animation_id}/theme")
def set_theme(db: DB, animation_id: str, body: ThemeIn) -> dict:
    """Cenário do vídeo: ``auto`` (pelo assunto) ou um dos temas de ``/animations/options``."""
    jobs.set_theme(db, animation_id, body.theme)
    return service.project_view(service.get_project(db, animation_id))


class RenderIn(BaseModel):
    caption_style: Literal["dynamic", "bold", "clean", "none"] | None = None
    voice: str | None = Field(default=None, max_length=60)
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    music: str | None = Field(default=None, max_length=300)
    music_volume: Literal["low", "medium", "high"] | None = None
    sfx: bool | None = None


class VoicePreviewIn(BaseModel):
    voice: str = Field(max_length=60)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    text: str | None = Field(default=None, max_length=300)


@router.post("/animations/{animation_id}/voice-preview")
def voice_preview(db: DB, animation_id: str, body: VoicePreviewIn) -> FileResponse:
    """Amostra de ~10 s da narração. Na primeira vez com uma voz do Piper, ela é baixada (~63 MB)."""
    path = jobs.voice_preview_file(db, animation_id, body.voice, body.speed, body.text)
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/animations/{animation_id}/render", status_code=status.HTTP_202_ACCEPTED)
def render_animation(db: DB, animation_id: str, body: RenderIn | None = None) -> dict:
    jobs.request_render(
        db,
        animation_id,
        body.caption_style if body else None,
        body.voice if body else None,
        body.speed if body else None,
        body.music if body else None,
        body.music_volume if body else None,
        body.sfx if body else None,
    )
    return service.project_view(service.get_project(db, animation_id))


@router.post("/animations/{animation_id}/render/cancel")
def cancel_render(db: DB, animation_id: str) -> dict:
    jobs.cancel_render(db, animation_id)
    return service.project_view(service.get_project(db, animation_id))


@router.get("/animations/{animation_id}/video")
def animation_video(db: DB, animation_id: str, download: bool = False) -> FileResponse:
    """Vídeo final (suporta Range, usado pelo player). ``?download=1`` baixa com nome amigável."""
    path, filename = jobs.video_file(db, animation_id)
    if download:
        return FileResponse(path, media_type="video/mp4", filename=filename)
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})


@router.get("/animations/{animation_id}/scenes/{scene_id}/preview")
def scene_preview(db: DB, animation_id: str, scene_id: str) -> FileResponse:
    """Quadro PNG da cena (540×960), gerado na hora com a arte e o texto atuais."""
    path = jobs.scene_preview_file(db, animation_id, scene_id)
    media = "image/jpeg" if path.suffix == ".jpg" else "image/png"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-store"})


@router.post("/trends/news/{cluster_id}/create-animation", status_code=status.HTTP_201_CREATED)
def create_from_news(db: DB, cluster_id: str) -> dict:
    """Cria só o rascunho (spec: sem iniciar nenhum custo); o roteiro é gerado no Studio."""
    project = service.create_project(
        db, {"input_type": "news_cluster", "news_cluster_id": cluster_id, "rights_confirmed": True}
    )
    return service.project_view(service.get_project(db, project.id))


class VideoLinkIn(BaseModel):
    mode: Literal["retell", "inspired"] | None = None


@router.post("/animations/{animation_id}/video-link", status_code=status.HTTP_202_ACCEPTED)
def start_video_link(db: DB, animation_id: str, body: VideoLinkIn | None = None) -> dict:
    """Baixa o vídeo do link, transcreve, olha os quadros e escreve a história (de novo, se já houver)."""
    video_link.start(db, animation_id, (body or VideoLinkIn()).mode)
    return service.project_view(service.get_project(db, animation_id))


@router.post("/animations/{animation_id}/video-link/cancel")
def cancel_video_link(db: DB, animation_id: str) -> dict:
    video_link.cancel(db, animation_id)
    return service.project_view(service.get_project(db, animation_id))
