"""Estilo da capa de acordo com o vídeo (Fase C-2).

* **Com IA** (``GEMINI_API_KEY``): o Gemini olha 4 quadros espalhados pelo vídeo e um trecho da fala e
  diz o gênero visual (jogo, desenho, conversa, notícia, esporte ou outro). Uma chamada por projeto: o
  estilo de um vídeo não muda de um corte para outro.
* **Sem IA ou se ela falhar:** pistas da fala (palavras de jogo, futebol, notícia); sem pistas, o estilo
  padrão. Medir cores não separa desenho de vídeo filmado com segurança, então isso fica só com a IA.

O texto curto da capa de cada corte vem da chamada que a seleção de trechos já faz (``cover_text``);
sem ela, ``local_cover_text`` resume o título do corte.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import unicodedata
from pathlib import Path

import httpx
from PIL import Image

from app.core.config import get_settings
from app.covers.design import STYLES
from app.covers.frames import grab_frame
from app.providers.gemini_client import GeminiError, generate_text

logger = logging.getLogger(__name__)

_KEYWORDS = {
    "game": (
        "jogo", "game", "gameplay", "missao", "mapa", "servidor", "gta", "minecraft", "free fire",
        "fortnite", "roblox", "boss", "level", "console", "controle", "player", "skin", "ranked",
        "respawn", "speedrun", "npc", "arma", "partida",
    ),
    "sports": (
        "gol", "futebol", "jogador", "campeonato", "torcida", "tecnico", "juiz", "placar", "escalacao",
        "brasileirao", "libertadores", "copa", "atacante", "goleiro", "zagueiro", "penalti",
    ),
    "news": (
        "governo", "ministro", "anunciou", "noticia", "policia", "presidente", "lei", "prefeitura",
        "deputado", "senado", "investigacao", "segundo o", "segundo a", "nesta segunda", "nesta terca",
    ),
}  # fmt: skip
_STOP_EDGE = {
    "e", "de", "do", "da", "dos", "das", "o", "a", "os", "as", "que", "um", "uma", "no", "na", "em",
    "para", "pra", "com", "por", "pelo", "pela", "ao", "se", "mas", "ou", "nos", "nas", "seu", "sua",
}  # fmt: skip
_FILLERS = {
    "entao", "resumindo", "olha", "gente", "tipo", "bom", "enfim", "ne", "assim", "cara", "pessoal",
    "galera", "basicamente", "sabe", "e", "ai", "bem", "agora", "ok", "beleza",
}  # fmt: skip


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return " " + re.sub(r"[^a-z0-9%]+", " ", t) + " "


def local_style(text: str) -> str:
    folded = _fold(text)
    scores = {style: sum(folded.count(f" {kw} ") for kw in words) for style, words in _KEYWORDS.items()}
    style, hits = max(scores.items(), key=lambda kv: kv[1])
    return style if hits >= 3 else "default"


def local_cover_text(title: str, max_words: int = 5) -> str:
    """Título do corte encurtado para a capa (sem reticências nem palavra solta no fim)."""
    words = [w for w in re.split(r"\s+", (title or "").replace("…", " ").strip()) if w]
    while len(words) > 3 and _fold(words[0]).strip() in _FILLERS:  # "Então, resumindo, ..."
        words.pop(0)
    words = words[:max_words]
    while len(words) > 2 and _fold(words[-1]).strip() in _STOP_EDGE:
        words.pop()
    return " ".join(words).strip(" ,.;:-")


def video_frames(video: Path, duration: float, count: int = 4) -> list[Image.Image]:
    out = []
    for k in range(count):
        t = duration * (0.12 + 0.76 * k / max(count - 1, 1))
        try:
            out.append(grab_frame(video, t, 512))
        except Exception:  # noqa: BLE001 - um quadro a menos não impede a detecção
            logger.warning("Quadro %.1fs ilegível para a detecção do estilo.", t)
    return out


_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "style": {"type": "STRING", "enum": list(STYLES)},
        "reason": {"type": "STRING"},
    },
    "required": ["style"],
}


def _jpeg_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def gemini_style(
    images: list[Image.Image], text: str, transport: httpx.BaseTransport | None = None
) -> tuple[str, str, str]:
    """(estilo, motivo, modelo). Levanta ``GeminiError``/``ValueError`` se a IA não servir."""
    prompt = (
        "Estas imagens são quadros de um vídeo que vai virar cortes para TikTok. Classifique o GÊNERO "
        "VISUAL do vídeo para escolher o estilo da capa:\n"
        "- game: gameplay ou tela de videogame (jogo de ação, mundo aberto, tiro, corrida, Minecraft...);\n"
        "- cartoon: desenho animado, animação 2D/3D, ilustração;\n"
        "- talk: pessoas conversando para a câmera, podcast, entrevista, vlog, aula falada;\n"
        "- news: telejornal, reportagem, imagens jornalísticas;\n"
        "- sports: partida ou lance esportivo;\n"
        "- default: qualquer outra coisa (gravação de tela, tutorial de computador, paisagem...).\n"
        "Responda com o estilo e um motivo curto em português.\n\n"
        f"Trecho da fala: {text[:600]}"
    )
    parts: list[dict] = [{"text": prompt}]
    parts += [{"inline_data": {"mime_type": "image/jpeg", "data": _jpeg_b64(img)}} for img in images]
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": _SCHEMA,
        },
    }
    raw, model = generate_text(body, transport)
    data = json.loads(raw)
    style = data.get("style")
    if style not in STYLES:
        raise ValueError(f"estilo desconhecido: {style}")
    return style, str(data.get("reason") or "")[:200], model


def detect_style(
    video: Path, duration: float, text: str, transport: httpx.BaseTransport | None = None
) -> dict:
    """{"style", "source": "gemini"|"local", "reason", "model"?}."""
    if get_settings().gemini_api_key.get_secret_value():
        images = video_frames(video, duration)
        if images:
            try:
                style, reason, model = gemini_style(images, text, transport)
                return {"style": style, "source": "gemini", "reason": reason, "model": model}
            except (GeminiError, ValueError, KeyError, json.JSONDecodeError) as exc:
                logger.warning(
                    "Estilo da capa pela IA falhou (%s); usando pistas da fala.", type(exc).__name__
                )
    style = local_style(text)
    reason = "pistas na fala" if style != "default" else "sem pistas claras de gênero"
    return {"style": style, "source": "local", "reason": reason}
