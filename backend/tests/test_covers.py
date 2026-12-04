"""Fase C-1: motor de capas (quadro, cores e os 6 estilos)."""

from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.covers import design, frames


def _frame(color=(40, 120, 220), detail: bool = True) -> Image.Image:
    img = Image.new("RGB", (640, 360), color)
    if detail:
        d = ImageDraw.Draw(img)
        for x in range(0, 640, 40):
            d.rectangle((x, 100, x + 18, 260), fill=(250, 250, 250))
        d.ellipse((260, 60, 380, 180), fill=(230, 40, 40))
    return img


def test_quadro_preto_ou_chapado_vale_zero_e_detalhado_vale_mais():
    assert frames.frame_score(Image.new("RGB", (320, 180), (0, 0, 0))) == 0.0
    assert frames.frame_score(Image.new("RGB", (320, 180), (128, 128, 128))) == 0.0
    blur = _frame().resize((40, 22)).resize((640, 360))
    assert frames.frame_score(_frame()) > frames.frame_score(blur) > 0


def test_cor_de_destaque_vem_do_video_ou_amarelo_se_cinza():
    azul = frames.palette(_frame((20, 60, 200)))
    assert azul["accent"][2] > azul["accent"][0]  # azul continua azul (mais viva)
    cinza = frames.palette(Image.new("RGB", (200, 200), (120, 120, 120)))
    assert cinza["accent"] == (255, 214, 10)


def test_palavra_de_destaque():
    assert design.emphasis_index(["80%", "FAZEM", "ISSO"]) == 0
    assert design.emphasis_index(["O", "ERRO", "QUE", "CUSTA", "CARO"]) == 3
    assert design.clean_text("  quase   caí no golpe ") == ["QUASE", "CAÍ", "NO", "GOLPE"]
    assert design.clean_text("") == ["ASSISTA"]


@pytest.mark.parametrize("style", list(design.STYLES))
def test_cada_estilo_gera_capa_9x16_com_texto_na_area_da_grade(style):
    frame = _frame()
    cover = design.render_cover(frame, "Você não vai acreditar nisso", style)
    assert cover.size == (1080, 1920) and cover.mode == "RGB"
    # duas capas com textos diferentes: o que muda entre elas é só a área do texto
    other = design.render_cover(frame, "Ninguém percebeu esse detalhe", style)
    diff = np.abs(np.asarray(cover, dtype=np.int16) - np.asarray(other, dtype=np.int16)).sum(axis=2) > 60
    rows = np.where(diff.mean(axis=1) > 0.02)[0]
    assert rows.size, "o estilo não desenhou texto"
    # o texto fica inteiro na área que a grade do perfil mostra
    assert rows.min() >= design.SAFE_TOP - 60 and rows.max() <= design.SAFE_BOTTOM + 60


def test_texto_longo_cabe_e_estilo_desconhecido_usa_padrao():
    longo = "uma frase bem comprida que não deveria caber de jeito nenhum na capa"
    assert design.render_cover(_frame(), longo, "inexistente").size == (1080, 1920)
    assert design.grid_preview(Image.new("RGB", (1080, 1920))).size == (1080, 1440)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg ausente")
def test_escolhe_o_quadro_com_conteudo_e_nao_a_tela_preta(tmp_path):
    video = tmp_path / "v.mp4"
    # 2 s de preto e depois 3 s de imagem de teste
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=320x240:d=2",
            "-f",
            "lavfi",
            "-i",
            "testsrc=s=320x240:d=3",
            "-filter_complex",
            "[0][1]concat=n=2:v=1:a=0",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],  # fmt: skip
        check=True,
    )
    t = frames.best_time(video, 0, 5, count=6)
    assert t > 2.0
    assert frames.grab_frame(video, t).size == (320, 240)


# --------------------------------------------------------------------------- C-2: estilo e texto
def test_estilo_pelas_pistas_da_fala():
    from app.covers import detect

    assert detect.local_style("na gameplay de hoje a missão no mapa novo e o boss") == "game"
    assert detect.local_style("que gol! o goleiro nem viu, o placar do campeonato virou") == "sports"
    assert detect.local_style("hoje eu quero falar sobre produtividade") == "default"


def test_texto_local_da_capa():
    from app.covers import detect

    assert (
        detect.local_cover_text("Então, resumindo, senha única para cada site, e…")
        == "senha única para cada site"
    )
    assert detect.local_cover_text("Quase caí num golpe do banco") == "Quase caí num golpe"


def test_estilo_pela_ia_manda_os_quadros_e_cai_para_a_fala_se_falhar(tmp_path, monkeypatch):
    import json as _json

    import httpx
    from pydantic import SecretStr

    from app.core.config import get_settings
    from app.covers import detect

    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    monkeypatch.setattr(detect, "video_frames", lambda v, d, count=4: [_frame()] * 2)
    sent: list[dict] = []

    def ok(req: httpx.Request) -> httpx.Response:
        sent.append(_json.loads(req.content))
        text = _json.dumps({"style": "cartoon", "reason": "desenho 2D"})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    r = detect.detect_style(tmp_path / "v.mp4", 30, "uma história", httpx.MockTransport(ok))
    assert r["style"] == "cartoon" and r["source"] == "gemini"
    parts = sent[0]["contents"][0]["parts"]
    assert sum("inline_data" in p for p in parts) == 2 and "GÊNERO" in parts[0]["text"]

    def ruim(req: httpx.Request) -> httpx.Response:
        text = _json.dumps({"style": "gta"})  # fora da lista: não confiamos
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    r = detect.detect_style(
        tmp_path / "v.mp4", 30, "o gol do campeonato, o goleiro e o placar", httpx.MockTransport(ruim)
    )
    assert r == {"style": "sports", "source": "local", "reason": "pistas na fala"}


def test_sem_chave_nem_chama_a_ia(tmp_path):
    from app.covers import detect

    r = detect.detect_style(tmp_path / "nao-existe.mp4", 30, "falando de produtividade")
    assert r["source"] == "local" and r["style"] == "default"
