"""Cenários desenhados pela IA para cada lugar da história (Fase V-1).

Cada lugar (``story["places"]``) vira um SVG pedido ao Gemini e guardado em ``storage/scenery``
pela chave ``art_key(descrição, variação)``: a mesma descrição reaproveita o mesmo desenho, em todas as
cenas e nos próximos episódios. O desenho roda num job (``studio.scenery``); enquanto não fica pronto
(ou se a IA falhar), a cena usa o cenário pronto mais parecido (``beat["location"]``).
"""

from __future__ import annotations

import logging
import threading

import httpx

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.animations import AnimationProject
from app.providers.gemini_client import generate_text
from app.studio_art.scenery import SceneryError, art_key, art_path, has_art, sanitize_svg, scenery_dir
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

SCENERY_TASK = "studio.scenery"
DRAW_TIMEOUT_SECONDS = 150
DRAW_ATTEMPTS = 2
http_transport: httpx.BaseTransport | None = None  # substituível nos testes

_drawing: set[str] = set()
_lock = threading.Lock()


def place_art(place: dict) -> str:
    return art_key(place.get("description") or place.get("name") or "", int(place.get("variant") or 0))


def failed_path(key: str):  # noqa: ANN201
    return scenery_dir() / f"{key}.failed.txt"


def place_status(place: dict) -> dict:
    key = place_art(place)
    if has_art(key):
        return {"art": key, "status": "ready", "error": None}
    with _lock:
        drawing = key in _drawing
    if drawing:
        return {"art": key, "status": "drawing", "error": None}
    failed = failed_path(key)
    if failed.exists():
        return {"art": key, "status": "failed", "error": failed.read_text(encoding="utf-8")[:300]}
    return {"art": key, "status": "pending", "error": None}


def ai_ready() -> bool:
    s = get_settings()
    return bool(s.gemini_api_key.get_secret_value())


def draw_prompt(name: str, description: str) -> str:
    return (
        "Desenhe o CENÁRIO DE FUNDO de uma cena de vídeo vertical animado em 2D, como código SVG.\n"
        "Estilo: cartoon vetorial chapado (como animação infantil moderna), cores vivas e harmoniosas, "
        "contornos escuros grossos (#1B1B1B, stroke-width 6 a 10), formas simples e arredondadas, "
        "sem texto, SEM pessoas e SEM animais (os personagens entram depois, na frente).\n"
        'Regras técnicas: <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">; preencha o '
        "quadro todo; o chão/piso começa por volta de y=1150 e vai até o fim; os personagens ficam em pé no "
        "centro (x de 250 a 830, pés em y≈1300), então NÃO ponha objetos grandes na frente desse espaço — "
        "deixe detalhes ricos nas laterais e no fundo; a faixa de baixo (y > 1450) é só chão simples, porque "
        "a legenda fica ali. Em lugares fechados (quarto, sala, cozinha, loja), os móveis que dizem que "
        "lugar é aquele (cama, sofá, fogão, balcão) ficam INTEIROS e bem visíveis numa lateral, e as paredes "
        "têm cor clara e quente; nada de prédios ou janelas de prédio fora de uma janela de verdade.\n"
        'Organize em TRÊS grupos, nesta ordem: <g id="ceu"> (céu ou parede do fundo, o mais distante), '
        '<g id="fundo"> (o cenário principal: chão, móveis, construções, árvores) e <g id="frente"> '
        "(poucos detalhes nas bordas laterais, mais perto da câmera, como folhas ou um vaso; pode ficar vazio).\n"
        "Use só rect, circle, ellipse, path, polygon, polyline, line, g e gradientes simples; sem <image>, "
        "sem <text>, sem <script>, sem filtros. Seja econômico: no máximo ~180 formas. Responda SÓ com o SVG.\n"
        f"Lugar: {name}. {description}"
    )


def draw_place(name: str, description: str, *, transport: httpx.BaseTransport | None = None) -> str:
    """Pede o desenho à IA, até ``DRAW_ATTEMPTS`` vezes. Devolve o SVG já limpo."""
    body = {
        "contents": [{"role": "user", "parts": [{"text": draw_prompt(name, description)}]}],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 32000},
    }
    last: Exception | None = None
    for _ in range(DRAW_ATTEMPTS):
        try:
            text, _model = generate_text(body, transport or http_transport, timeout=DRAW_TIMEOUT_SECONDS)
            return sanitize_svg(text)
        except SceneryError as exc:  # cortado, vazio... tenta de novo
            last = exc
            logger.warning("Desenho do cenário inválido: %s", exc)
    raise last or SceneryError("a IA não desenhou")


def ensure_place(place: dict, *, transport: httpx.BaseTransport | None = None) -> bool:
    """Garante o desenho do lugar. True se ficou pronto; False se falhou (marca a falha)."""
    key = place_art(place)
    if has_art(key):
        return True
    with _lock:
        if key in _drawing:
            return False
        _drawing.add(key)
    try:
        svg = draw_place(place.get("name") or "", place.get("description") or "", transport=transport)
        art_path(key).write_text(svg, encoding="utf-8")
        failed_path(key).unlink(missing_ok=True)
        return True
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira "falhou" com motivo, e a cena usa a reserva
        logger.warning("Cenário %s não foi desenhado: %s", key, exc)
        failed_path(key).write_text(f"{type(exc).__name__}: {exc}"[:300], encoding="utf-8")
        return False
    finally:
        with _lock:
            _drawing.discard(key)


def story_of(p: AnimationProject) -> dict | None:
    script = p.script_json or {}
    return script.get("story") if script.get("kind") == "story" else None


def pending_places(story: dict | None) -> list[dict]:
    return [pl for pl in (story or {}).get("places") or [] if place_status(pl)["status"] == "pending"]


def request_scenery(p: AnimationProject, *, retry_failed: bool = False) -> bool:
    """Põe o desenho dos lugares que faltam na fila. Devolve se enfileirou."""
    story = story_of(p)
    if not story or not ai_ready():
        return False
    if retry_failed:
        for pl in story.get("places") or []:
            failed_path(place_art(pl)).unlink(missing_ok=True)
    if not pending_places(story):
        return False
    get_dispatcher().enqueue(SCENERY_TASK, p.id)
    return True


def ensure_project(project_id: str, on_place=None) -> None:  # noqa: ANN001
    """Desenha (em sequência) os lugares que ainda não têm desenho. Usado pelo job e antes do render."""
    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        story = story_of(p) if p else None
    if not story or not ai_ready():
        return
    places = pending_places(story)
    for i, pl in enumerate(places):
        if on_place:
            on_place(i, len(places), pl)
        ensure_place(pl)


def run_scenery(project_id: str) -> None:
    ensure_project(project_id)
