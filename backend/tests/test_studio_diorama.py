"""Studio 3D (maquete low-poly): roteiro, tempos, placar, cenário e render."""

import json
import wave

import numpy as np
import pytest

from app.core.errors import AppError
from app.services.studio import diorama, tts
from app.studio_art.diorama import hud
from app.studio_art.diorama.film import Film
from app.studio_art.diorama.kinds import KINDS
from app.studio_art.diorama.mesh import MESHES, mesh_array

SCRIPT = {
    "title": "Sítio parado",
    "counter": {"label": "Fatura por mês", "note": "valores de exemplo"},
    "scenes": [
        {
            "type": "gancho",
            "narration": "Um sítio parado. | Rende zero. | Divide em dois.",
            "lines": ["Sítio parado", {"text": "= R$ 0", "color": "vermelho", "big": True}],
        },
        {"type": "pedaco", "kind": "horta", "value": 5000, "narration": "Primeiro, horta. | Cinco mil."},
        {
            "type": "momento",
            "place": "campo",
            "value": -800,
            "narration": "A bomba queimou. | Menos oitocentos.",
            "friend": {"hat": "bone"},
        },
        {"type": "pedaco", "kind": "peixes", "value": 1250, "narration": "Depois, peixe. | Mais um pouco."},
        {"type": "total", "tag": "Entra", "chips": ["ração"], "narration": "Somando tudo. | Entra. | Ração."},
        {"type": "pergunta", "text": "Qual você faria?", "narration": "Comenta aí!"},
    ],
}


def _film() -> Film:
    script = diorama.normalize(SCRIPT)
    return Film(script, diorama.estimate(script), (270, 480))


def test_deixas_viram_indice_da_palavra():
    assert diorama.split_cues("um real | mas divide | tudo") == ("um real mas divide tudo", [2, 4])
    assert diorama.split_cues("sem deixa") == ("sem deixa", [])
    assert diorama.split_cues("deixa no fim |") == ("deixa no fim", [2])  # não passa da última palavra


@pytest.mark.parametrize(
    "scene",
    [
        {"type": "outro", "narration": "x"},
        {"type": "pedaco", "kind": "horta", "narration": " | "},
        {"type": "pedaco", "kind": "ovni", "narration": "x"},
        {"type": "pedaco", "kind": "horta", "narration": "x", "value": "muito"},
        {"type": "pedaco", "kind": "horta", "narration": "x", "value": float("nan")},
    ],
)
def test_roteiro_invalido(scene):
    with pytest.raises(AppError):
        diorama.normalize({"scenes": [scene]})


def test_limites_do_roteiro():
    plot = {"type": "pedaco", "kind": "horta", "narration": "x"}
    with pytest.raises(AppError):
        diorama.normalize({"scenes": []})
    with pytest.raises(AppError):
        diorama.normalize({"scenes": [plot] * 7})
    look = diorama.normalize({"scenes": [plot], "protagonist": {"shirt": "azul,mal", "hat": "coroa"}})
    assert look["protagonist"] == diorama.DEFAULT_LOOK  # aparência inválida não quebra o vídeo


def test_placar_soma_ganhos_e_prejuizos_na_deixa():
    film = _film()
    assert [v for _, v in film.gains] == [5000, -800, 1250]
    at = film.gains[0][0]
    assert film.total_at(at - 0.01) == 0
    assert film.total_at(at + 1) == 5000
    assert film.total_at(film.duration) == 5450
    assert ("coin" in {n for _, n in film.sfx()}) and ("stinger" in {n for _, n in film.sfx()})


def test_formatos_do_placar():
    assert hud.money(12250) == "R$ 12.250" and hud.money(-800) == "- R$ 800"
    assert [hud.short(v) for v in (5000, 1250, 800, 2_500_000)] == ["5 mil", "1,25 mil", "800", "2,5 mi"]


def test_todas_as_pecas_e_tipos_montam():
    for name in MESHES:
        mesh = mesh_array(name)
        assert len(mesh) and np.isfinite(mesh).all(), name
        assert np.allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-3), name
    for n in range(1, 7):  # 1 a 6 pedaços: a grade se ajusta
        kinds = list(KINDS)[(n - 1) * 3 : (n - 1) * 3 + n]
        scenes = [{"type": "pedaco", "kind": k, "narration": "um dois"} for k in kinds]
        script = diorama.normalize({"scenes": scenes})
        film = Film(script, diorama.estimate(script), (270, 480))
        assert set(film.stage.items) <= set(MESHES) | {k for k in film.stage.items if ":" in k}


def test_camera_continua_entre_as_cenas():
    film = _film()
    for beat in film.beats[1:]:
        a, b = film.camera(beat.start - 0.001), film.camera(beat.start + 0.001)
        assert max(abs(p - q) for p, q in zip(a, b, strict=True)) < 0.3  # sem pulo


def _fake_voice(monkeypatch):
    def synth(text, dest, *, voice=None, length_scale=None):
        words = text.split()
        n = int(22050 * 0.12 * len(words))
        tone = (np.sin(np.arange(n) * 0.06) * 9000).astype("<i2")
        with wave.open(str(dest), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(np.concatenate([tone, np.zeros(22050, "<i2")]).tobytes())  # 1 s de silêncio
        spoken = [{"text": w, "start": i * 0.12, "end": (i + 1) * 0.12} for i, w in enumerate(words)]
        tts.words_path(dest).write_text(json.dumps(spoken), encoding="utf-8")
        return tts.SpeechResult(dest, n / 22050 + 1, 22050)

    monkeypatch.setattr(tts, "synthesize", synth)


def test_narracao_junta_as_falas_com_os_tempos(tmp_path, monkeypatch):
    _fake_voice(monkeypatch)
    beats, words, audio = diorama.narrate(diorama.normalize(SCRIPT), tmp_path, voice="x", speed=1)
    assert tts.wav_duration(audio) == pytest.approx(beats[-1].end, abs=0.01)
    assert all(a.end == pytest.approx(b.start) for a, b in zip(beats, beats[1:], strict=False))
    assert beats[1].cues == [pytest.approx(beats[1].start + 2 * 0.12, abs=0.01)]
    assert beats[1].end - beats[1].start < 1  # o silêncio que sobra na fala é cortado
    assert [w["start"] for w in words] == sorted(w["start"] for w in words)


def test_render_completo(tmp_path, monkeypatch):
    moderngl = pytest.importorskip("moderngl")
    try:
        moderngl.create_standalone_context(require=330).release()
    except Exception:  # noqa: BLE001
        pytest.skip("sem OpenGL 3.3 nesta máquina")
    _fake_voice(monkeypatch)
    seen = []
    result = diorama.render(
        SCRIPT, tmp_path, music=None, size=(270, 480), fps=10, on_progress=lambda p, _m: seen.append(p)
    )
    assert result.path.exists() and (result.width, result.height) == (270, 480)
    assert seen == sorted(seen) and seen[-1] == 100
    from PIL import Image

    png = diorama.still(SCRIPT, tmp_path / "cena.png", 1, size=(270, 480))
    assert np.asarray(Image.open(png)).std() > 20  # tem desenho, não é tela lisa
