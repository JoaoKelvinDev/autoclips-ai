"""Arte própria do Studio: personagens e objetos em SVG + rasterização com cache (resvg)."""

from __future__ import annotations

import io
from functools import lru_cache

from PIL import Image

from app.studio_art.characters import character_svg
from app.studio_art.props import PROPS, prop_svg


def _raster(svg: str) -> Image.Image:
    import resvg_py  # noqa: PLC0415

    png = bytes(resvg_py.svg_to_bytes(svg_string=svg))
    return Image.open(io.BytesIO(png)).convert("RGBA")


@lru_cache(maxsize=256)
def character_image(
    kind: str, width: int, mouth_open: bool = False, emotion: str | None = None, flip: bool = False
) -> Image.Image:
    """Personagem rasterizado; ``emotion`` troca sobrancelhas/boca; ``flip`` espelha (olhando para o lado)."""
    img = _raster(character_svg(kind, mouth_open=mouth_open, width=width, emotion=emotion))
    return img.transpose(Image.FLIP_LEFT_RIGHT) if flip else img


@lru_cache(maxsize=256)
def prop_image(key: str, size: int) -> Image.Image:
    return _raster(prop_svg(key, size=size))


__all__ = ["character_image", "prop_image", "PROPS"]
