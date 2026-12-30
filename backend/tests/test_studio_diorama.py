"""Studio 3D (maquete low-poly): roteiro, tempos, placar, cenário e render."""

import json
import time
import wave

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import create_limiter
from app.main import app
from app.services.studio import diorama, diorama_writer, service, tts
from app.services.studio import render as sr
from app.studio_art.diorama import acting, bodies, hud, sets
from app.studio_art.diorama.film import Film
from app.studio_art.diorama.kinds import KINDS
from app.studio_art.diorama.mesh import MESHES, mesh_array
from app.studio_art.diorama.worlds import WORLDS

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
    look = diorama.normalize({"scenes": [plot], "protagonist": {"shirt": "azul,mal", "hat": "cartola"}})
    assert look["cast"][0]["body"]["top"] == "#2F6FD0"  # aparência inválida não quebra o vídeo
    assert diorama.normalize(look) == look  # salvar de novo não muda nada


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
        kinds = list(KINDS)[(n - 1) * 6 : n * 6][:n]  # os 41 tipos aparecem ao menos em parte
        scenes = [{"type": "pedaco", "kind": k, "narration": "um dois"} for k in kinds]
        script = diorama.normalize({"scenes": scenes})
        film = Film(script, diorama.estimate(script), (270, 480))
        assert set(film.stage.items) <= set(MESHES) | {k for k in film.stage.items if ":" in k}


def test_todos_os_lugares_cabem_no_terreno():
    names = list(KINDS)
    for start in range(0, len(names), 6):
        scenes = [{"type": "pedaco", "kind": k, "narration": "um dois"} for k in names[start : start + 6]]
        script = diorama.normalize({"scenes": scenes})
        film = Film(script, diorama.estimate(script), (270, 480))
        assert {k for k in film.stage.items if ":" not in k} <= set(MESHES)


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

    png = diorama.stills(SCRIPT, tmp_path / "previas", size=(270, 480))[1]
    assert np.asarray(Image.open(png)).std() > 20  # tem desenho, não é tela lisa


def test_mundos_clima_e_luz():
    for world in WORLDS:
        scenes = [
            {"type": "pedaco", "kind": "casa", "narration": "um dois"},
            {"type": "momento", "place": "1", "narration": "um dois", "time": "noite", "weather": "chuva"},
        ]
        script = diorama.normalize({"world": world, "scenes": scenes})
        film = Film(script, diorama.estimate(script), (270, 480))
        assert film.stage.items.get("drop")
        assert film.light(0)[6] == 0 and film.light(film.duration)[6] == 1  # as janelas acendem à noite
    odd = diorama.normalize({"world": "ovni", "scenes": [{"type": "momento", "place": 9, "narration": "x"}]})
    assert odd["world"] == "sitio" and odd["scenes"][0]["place"] == "porteira"


def test_mundo_aberto_sem_cerca_e_diferente_em_cada_historia():
    maps = []
    for title in ("A", "B"):
        scenes = [{"type": "pedaco", "kind": "predio", "narration": "um dois"} for _ in range(6)]
        script = diorama.normalize({"title": title, "scenes": scenes})
        film = Film(script, diorama.estimate(script), (270, 480))
        assert not {"fence", "hedge", "wall", "rail"} & set(film.stage.items)
        spots = [(p.x, p.z) for p in film.places]
        gaps = [np.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(spots) for b in spots[:i]]
        assert min(gaps) > 21  # um lugar não invade o outro
        again = Film(script, diorama.estimate(script), (270, 480))
        assert spots == [(p.x, p.z) for p in again.places]  # a prévia e o vídeo têm o mesmo mapa
        maps.append(spots)
    assert maps[0] != maps[1]


def test_so_abre_a_vista_nas_cenas_de_perto():
    film = _film()
    by_type = {b.scene["type"]: film.hide(b.end - 0.01)[2] for b in film.beats}
    assert by_type["pedaco"] == by_type["momento"] == 1 and by_type["gancho"] == by_type["total"] == 0


IMPROVED = {
    "title": "O bilhete no farol",
    "story": "Lia achou um bilhete no farol, à noite. " * 12,
    "changes": ["Comecei pelo mistério"],
    "facts": ["Lia tem 9 anos"],
    "world": "praia",
    "why_world": "O farol fica no litoral.",
    "places": [{"kind": "farol", "name": "Farol velho"}, {"kind": "ovni", "name": "x"}],
    "money": False,
    "music": "tense",
    "characters": [
        {"name": "Lia", "about": "menina de 9 anos", "rig": "pessoa"},
        {"name": "Bidu", "about": "cachorro", "rig": "bicho"},
    ],
}
DRAWN = {
    "characters": [
        {
            "name": "Lia",
            "height": 1.2,
            "top": "#FF0000",
            "parts": [
                {"on": "cabeca", "shape": "bola", "color": "#112233", "y": 0.9, "w": 1.1, "h": 0.5, "d": 1},
                {"on": "nada", "shape": "bola"},
            ],
        }
    ]
}


TOWER = {"shape": "saia", "color": "#FF0000", "w": 5, "h": 9, "d": 5}
PLACE = {
    "name": "Farol velho",
    "ground": "#ABCDEF",
    "objects": [
        {"name": "farol", "x": 0, "z": -3, "parts": [TOWER, {"shape": "caixa", "y": 14, "h": 1}]},
        {
            "name": "luz",
            "x": 0,
            "z": -3,
            "move": "roda",
            "parts": [{"shape": "caixa", "y": 8, "w": 6, "h": 0.5}],
        },
        {"name": "vazio", "parts": [{"shape": "ovni"}]},
    ],
}
SCENERY = {
    "ground": "#112233",
    "sea": True,
    "objects": [
        {"name": "concha", "where": "perto", "amount": "muito", "parts": [{"shape": "folhagem", "w": 2}]},
        {"name": "morro", "where": "fundo", "parts": [{"shape": "piramide", "w": 9, "h": 2, "d": 9}]},
    ],
}


def _ai_scenes(words: int) -> dict:
    text = " ".join(["não"] * words)
    return {
        "scenes": [
            {"type": "gancho", "narration": text, "lines": [{"text": "O bilhete"}]},
            {"type": "pedaco", "kind": "farol", "name": "Farol velho", "value": 500, "narration": text},
            {
                "type": "momento",
                "place": "1",
                "narration": text,
                "time": "noite",
                "acts": [
                    {"who": "Lia", "do": "abraca", "feel": "amor", "part": 1},
                    {"who": "o Bidu", "do": "comemora", "feel": "alegria", "part": 1},
                    {"who": "Ninguém", "do": "ri", "feel": "alegria", "part": 1},
                ],
            },
            {"type": "total", "narration": "conta que não existe"},
            {"type": "pergunta", "text": "Você leria?", "narration": text},
        ],
    }


@pytest.fixture
def gemini(monkeypatch):
    """IA de mentira: melhora a história e devolve as cenas (a 1ª versão vem curta demais)."""
    calls: list[str] = []
    state = {"fail": False}

    def handler(req: httpx.Request) -> httpx.Response:
        prompt = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        calls.append(prompt)
        if state["fail"]:
            return httpx.Response(503)
        if "MELHORE A HISTÓRIA" in prompt:
            data = IMPROVED
        elif "PROJETE CADA LUGAR" in prompt:
            data = {"places": [{**PLACE, "ground": state.get("ground", "#ABCDEF")}]}
        elif "PROJETE A PAISAGEM" in prompt:
            data = SCENERY
        elif "escultor" in prompt[:60]:
            data = {**DRAWN, "characters": [{**DRAWN["characters"][0], "top": state.get("top", "#FF0000")}]}
        else:
            data = _ai_scenes(29 if "versão anterior" in prompt else 4)
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]}
        )

    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(handler))
    return calls, state


@pytest.fixture
def client():
    create_limiter.reset()
    with TestClient(app) as c:
        yield c


def _create(client, **extra) -> dict:
    body = {
        "input_type": "text",
        "text": "A menina Lia tem 9 anos e achou um bilhete no farol. Ela ficou com medo. Mas foi ver.",
        "visual_style": "maquete_3d",
        "target_duration_seconds": 45,
        "rights_confirmed": True,
        **extra,
    }
    res = client.post("/api/v1/animations", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def test_toda_historia_enviada_e_melhorada_com_ambiente_proprio(client, gemini):
    calls, _ = gemini
    p = _create(client)
    assert p["objective"] == "story" and p["render"]["speed"] == 0.9
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    script, improved = p["script"]["diorama"], p["script"]["improved"]
    assert "Lia tem 9 anos" in calls[0] and "SAGRADOS" in calls[0]
    assert len(calls) == 6  # melhorar, elenco, lugar, paisagem, cenas curtas demais, cenas de novo
    place = script["scenes"][1]
    assert place["set"]["ground"] == "#ABCDEF" and len(place["set"]["objects"]) == 2  # o vazio cai fora
    assert script["scenery"]["sea"]
    red, green, blue = (int(script["scenery"]["ground"][i : i + 2], 16) for i in (1, 3, 5))
    assert blue > green > red > 90  # o chão quase preto clareou, no mesmo tom
    assert p["title"] == "O bilhete no farol" and p["render"]["music"] == "tense"
    assert script["world"] == "praia" and improved["changes"] and len(improved["places"]) == 1
    assert not any(s["type"] == "total" or s.get("value") for s in script["scenes"])  # não é sobre dinheiro
    lia, bidu = script["cast"]
    assert lia["body"]["top"] == "#FF0000" and len(lia["body"]["parts"]) == 1  # peça inválida cai fora
    assert bidu["body"]["rig"] == "bicho"  # a IA pulou o cachorro: ele ganha um corpo mesmo assim
    assert [(a["who"], a["do"]) for a in script["scenes"][2]["acts"]] == [
        ("lia", "abraca"),
        ("bidu", "comemora"),
    ]

    # editar desfaz a aprovação; aprovar já cria as cenas
    pid = p["id"]
    approved = client.post(f"/api/v1/animations/{pid}/script/approve").json()
    assert len(approved["scenes"]) == 4 and approved["script_approved_at"]
    sid = approved["scenes"][0]["id"]
    assert client.patch(f"/api/v1/animations/{pid}/scenes/{sid}", json={"layout": "x"}).status_code == 409
    script["scenes"][0]["narration"] = "Outro começo."
    saved = client.patch(f"/api/v1/animations/{pid}/diorama", json={"diorama": script}).json()
    assert saved["script_approved_at"] is None and saved["scenes"] == []
    assert saved["script"]["diorama"]["scenes"][0]["narration"] == "Outro começo."
    script["scenes"][0]["narration"] = " "
    assert client.patch(f"/api/v1/animations/{pid}/diorama", json={"diorama": script}).status_code == 422


def test_criar_outro_visual_para_o_personagem(client, gemini):
    calls, state = gemini
    pid = _create(client)["id"]
    client.post(f"/api/v1/animations/{pid}/script")
    client.post(f"/api/v1/animations/{pid}/script/approve")
    state["top"] = "#00FF00"
    url = f"/api/v1/animations/{pid}/diorama/cast"
    p = client.post(f"{url}/lia", json={"wish": "roupa verde"}).json()
    assert p["script"]["diorama"]["cast"][0]["body"]["top"] == "#00FF00" and "roupa verde" in calls[-1]
    assert p["script_approved_at"] is None and len(p["script"]["diorama"]["cast"]) == 2
    assert client.post(f"{url}/fulano", json={}).status_code == 404
    state["fail"] = True
    assert client.post(f"{url}/lia", json={}).status_code == 503  # o visual atual continua
    now = client.get(f"/api/v1/animations/{pid}").json()
    assert now["script"]["diorama"]["cast"][0]["body"]["top"] == "#00FF00"


def test_criar_outro_lugar_e_outra_paisagem(client, gemini):
    calls, state = gemini
    pid = _create(client)["id"]
    url = f"/api/v1/animations/{pid}/diorama/places"
    assert client.get(f"{url}/paisagem/preview").status_code == 404  # ainda sem roteiro
    client.post(f"/api/v1/animations/{pid}/script")
    client.post(f"/api/v1/animations/{pid}/script/approve")
    state["ground"] = "#00FF00"
    p = client.post(f"{url}/1", json={"wish": "telhado azul"}).json()
    assert p["script"]["diorama"]["scenes"][1]["set"]["ground"] == "#00FF00" and "telhado azul" in calls[-1]
    assert p["script_approved_at"] is None
    assert (
        client.post(f"{url}/paisagem", json={"wish": "outono"}).status_code == 200 and "outono" in calls[-1]
    )
    assert client.post(f"{url}/2", json={}).status_code == client.post(f"{url}/x", json={}).status_code == 404
    assert client.get(f"{url}/9/preview").status_code == 404
    state["fail"] = True
    assert client.post(f"{url}/1", json={}).status_code == 503  # o desenho atual continua


def test_lugar_criado_pela_ia_e_corrigido_e_nao_invade_o_palco():
    project = sets.clean_set(PLACE)
    messy = {
        "objects": [
            *PLACE["objects"],
            {"name": "caixote", "x": 0, "z": -3, "parts": [{"shape": "caixa", "w": 1.5, "h": 1.5, "d": 1.5}]},
            {"name": "muralha", "x": 9, "z": 5, "parts": [{"shape": "caixa", "w": 18, "h": 2, "d": 18}]},
            {"name": "lago", "x": -5, "z": 2, "parts": [{"shape": "agua", "w": 5, "h": 1, "d": 4}]},
            {"name": "horta", "cols": 99, "rows": 99, "parts": [{"shape": "cone", "w": 1, "h": 1, "d": 1}]},
            {"name": "fumaça", "y": 9, "move": "sobe", "parts": [{"shape": "bola", "h": float("nan")}]},
        ]
    }
    for raw in (PLACE, messy):
        scene = {"type": "pedaco", "kind": "farol", "narration": "um dois três", "set": raw}
        script = diorama.normalize({"scenes": [scene], "scenery": SCENERY})
        assert diorama.normalize(script) == script
        film = Film(script, diorama.estimate(script), (270, 480))
        made = {
            k: v for k, v in film.stage.items.items() if k in film.stage.meshes and len(v) <= sets.MAX_COPIES
        }
        assert made and np.isfinite(np.concatenate([film.stage.meshes[k] for k in made])).all()
        place = film.places[0]
        for name, rows in made.items():
            if name in film.world.reach:  # paisagem
                continue
            reach = np.abs(film.stage.meshes[name][:, :3])
            for x, _, z, yaw, size, *_ in rows:
                dx, dz, turn = x - place.x, z - place.z, yaw - place.turn
                ahead = np.sin(place.turn) * dx + np.cos(place.turn) * dz
                deep = abs(np.sin(turn)) * reach[:, 0].max() + abs(np.cos(turn)) * reach[:, 2].max()
                assert ahead + deep * size < 5.3  # o elenco atua em 6,6
    tower, boxes, _, _ = sets._build(json.dumps(project["objects"][0]["parts"]), "parado")
    assert tower[:, 1].max() == pytest.approx(10, abs=0.1)  # a peça solta em y=14 desceu até o topo da torre
    x, z = sets._free_spot(0, -3, (0.75, 0.75), 1.5, [sets._turned(b, 0, -3, 0, 1) for b in boxes])
    assert abs(x) > 2 or abs(z + 3) > 2  # o caixote saiu de dentro da torre
    assert sets.clean_set({"objects": [{"parts": []}]}) is None and sets.clean_scenery({"objects": 3}) is None


def test_volta_de_camera_no_lugar(tmp_path):
    from PIL import Image

    scene = {"type": "pedaco", "kind": "farol", "narration": "um dois três", "set": PLACE}
    script = {"scenes": [scene], "scenery": SCENERY}
    for key in ("1", "paisagem"):
        with Image.open(diorama.tour(script, key, tmp_path / f"{key}.webp", size=(80, 80))) as im:
            assert im.n_frames > 20 and np.asarray(im.convert("RGB")).std() > 10


def test_ia_fora_do_ar_vira_rascunho_com_o_texto_da_pessoa(client, gemini):
    _, state = gemini
    state["fail"] = True
    p = _create(client)
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    script = p["script"]["diorama"]
    assert p["script"]["provider"] == "template" and "IA não respondeu" in p["script"]["notes"][0]
    assert script["world"] == "praia" and "farol" in {s.get("kind") for s in script["scenes"]}
    assert "Ela ficou com medo." in " ".join(s["narration"] for s in script["scenes"])


def test_rascunho_local_aguenta_qualquer_tamanho():
    for text in ("Oi", "palavra " * 1200, "Frase curta. " * 200, "O rei foi ao castelo. O cavalo fugiu."):
        script = diorama_writer.local_script("Título", text)
        assert 3 <= len(script["scenes"]) <= diorama.MAX_SCENES
        assert Film(script, diorama.estimate(script), (270, 480)).duration > 0
    assert script["world"] == "reino"


def test_render_pelo_studio(client, monkeypatch, tmp_path):
    p = _create(client)
    pid = p["id"]
    client.post(f"/api/v1/animations/{pid}/script")
    client.post(f"/api/v1/animations/{pid}/script/approve")
    seen = {}

    def fake(script, work_dir, **kw):
        seen.update(kw, script=script)
        work_dir.mkdir(parents=True, exist_ok=True)
        (work_dir / "video.mp4").write_bytes(b"x")
        return sr.RenderResult(work_dir / "video.mp4", 12.0, 1080, 1920, [])

    monkeypatch.setattr(diorama, "render", fake)
    assert client.post(f"/api/v1/animations/{pid}/render", json={}).status_code == 202
    for _ in range(100):
        r = client.get(f"/api/v1/animations/{pid}").json()["render"]
        if r["status"] not in ("queued", "rendering"):
            break
        time.sleep(0.05)
    assert r["status"] == "completed" and r["has_video"] and not r["outdated"]
    assert seen["voice"] == "edge-antonio" and seen["speed"] == 0.9 and seen["script"]["scenes"]


def test_placar_so_mostra_valor_que_a_pessoa_escreveu():
    assert diorama_writer._numbers("tinha 300 reais, 1.200, 5,50 e 2 mil") == {300, 1200, 5.5, 2000}
    improved = {**IMPROVED, "money": True}
    plot = {"type": "pedaco", "kind": "loja", "narration": "é"}
    data = {
        "counter": {"note": "valores reais"},
        "scenes": [
            {**plot, "value": 300},
            {**plot, "value": -50},
            {**plot, "value": -300},
            {**plot, "value": 300},
            {"type": "total", "narration": "é", "chips": ["conserto", "gasto: 400"]},
        ],
    }
    script = diorama_writer.tidy(data, improved, "Eu tinha 300 reais.")
    assert [s.get("value") for s in script["scenes"]] == [0, 0, 0, 300, None]
    assert script["scenes"][4]["chips"] == ["conserto"] and script["counter"]["note"] == ""
    loose = diorama_writer.tidy(data, improved, "Eu tinha pouco dinheiro.")
    assert loose["counter"]["note"] == "valores de exemplo" and loose["scenes"][1]["value"] == -50


def test_arruma_o_que_a_ia_erra():
    plot = {"type": "pedaco", "kind": "praca", "name": "Praca Central", "narration": "é"}
    data = {
        "scenes": [
            plot,
            {**plot, "kind": "igreja", "name": "Igreja"},
            {
                "type": "momento",
                "place": "1",
                "narration": "é",
                "acts": [{"who": "Bidu", "do": "senta", "feel": "calma", "part": 1}],
                "lines": [{"text": "NAO"}],
            },
            {"type": "momento", "place": "1", "narration": "é"},
            {**plot, "kind": "casa"},
            {"type": "pergunta", "text": "E aí?", "narration": "La estava o Bidu, ninguem sabia!"},
        ]
    }
    scenes = diorama_writer.tidy(data, IMPROVED, "Não foi fácil na praça.")["scenes"]
    assert scenes[0]["name"] == "Praça Central" and scenes[2]["lines"][0]["text"] == "NÃO"
    assert scenes[2]["place"] == 2 and [a["who"] for a in scenes[2]["acts"]] == ["bidu"]
    assert scenes[3]["place"] == 1 and {a["who"] for a in scenes[3]["acts"]} == {"lia"}
    assert scenes[5]["type"] == "momento" and scenes[5]["place"] == 3  # o desfecho
    assert "ninguém" in scenes[5]["narration"]
    assert scenes[6]["narration"] == "E aí?"


def test_lugar_repetido_nao_e_construido_de_novo():
    cave = {"type": "pedaco", "kind": "caverna", "name": "Gruta", "narration": "é"}
    house = {"type": "pedaco", "kind": "casa", "name": "Casa", "narration": "é"}
    act = {"type": "momento", "narration": "é"}
    scenes = [cave, cave, {**act, "place": "2"}, house, {**act, "place": "3"}, {**act, "place": "1"}]
    out = diorama_writer.tidy({"scenes": scenes}, IMPROVED)["scenes"]
    assert [s["type"] for s in out] == ["pedaco", "momento", "momento", "pedaco", "momento", "momento"]
    assert [s["place"] for s in out if s["type"] == "momento"] == [1, 1, 2, 1]


def test_video_sempre_termina_com_pergunta():
    act = {"type": "momento", "narration": "é", "time": "noite"}
    out = diorama_writer._with_question({"scenes": [act]})["scenes"]
    assert out[-1]["type"] == "pergunta" and out[-1]["time"] == "noite"
    assert len(diorama_writer._with_question({"scenes": out})["scenes"]) == 2


def test_roteiro_sem_acento_e_recusado():
    with pytest.raises(AppError):
        diorama_writer.tidy({"scenes": [{"type": "momento", "narration": "nao " * 70}]}, IMPROVED)


def test_todo_personagem_faz_todas_as_acoes():
    """Pose sempre finita e osso nunca some, para qualquer corpo e qualquer ação."""
    wild = {"rig": "pessoa", "height": 99, "head": "x", "neck": float("nan"), "parts": [{"on": "pe"}, 3]}
    specs = [wild, {"rig": "flutua"}, bodies.improvised("Vovó Nena", "avó"), *map(bodies.pet, bodies.PETS)]
    for spec in specs:
        body = bodies.Body(bodies.clean_body(spec))
        assert np.isfinite(body.array).all() and body.array[:, 9].max() < len(bodies.BONES)
        for do in acting.ACTIONS:
            for feel in acting.FEELS:
                for t in (0.0, 0.3, 1.7):
                    m = acting.matrices(body, acting.pose(body, do, feel, t, t, t), (0, 0), 0.3)
                    assert m.shape == (len(bodies.BONES), 4, 4) and np.isfinite(m).all()
                    assert (np.abs(np.linalg.det(m[:, :3, :3])) > 0).all()


def test_roteiro_antigo_vira_elenco():
    dog = {"type": "momento", "narration": "a", "friend": {"animal": "cachorro"}}
    script = diorama.normalize({"protagonist": {"hat": "palha"}, "scenes": [dog, dog]})
    assert [c["id"] for c in script["cast"]] == ["protagonista", "cachorro"]
    assert {a["who"] for a in script["scenes"][1]["acts"]} == {"protagonista", "cachorro"}
    alone = {"type": "momento", "narration": "a", "acts": [{"who": "protagonista", "do": "abraca"}]}
    assert diorama.normalize({"scenes": [alone]})["scenes"][0]["acts"][0]["do"] == "comemora"


def test_chapeu_e_mascara_nao_tapam_o_rosto():
    mask = {"on": "cabeca", "shape": "caixa", "y": 0.5, "z": 0.0, "w": 1.2, "h": 1.2, "d": 1.4}
    part = bodies.clean_body({"parts": [mask]})["parts"][0]
    assert part["z"] + part["d"] < 0.9


def test_personagem_anda_ate_o_lugar_e_a_camera_acompanha():
    acts = [
        {"who": "protagonista", "do": "corre", "part": 1},
        {"who": "protagonista", "do": "chora", "feel": "tristeza", "part": 2},
    ]
    scene = {"type": "momento", "place": "campo", "narration": "a b c d e f | g h i j k l", "acts": acts}
    script = diorama.normalize({"scenes": [scene]})
    film = Film(script, diorama.estimate(script), (270, 480))
    root = [film.actors(t, 0.2)[0][1][0][0, 3] for t in (0.3, 0.6, 1.0, 3.0)]
    assert root[0] < root[1] < root[2] <= root[3] == pytest.approx(film._spot(film.beats[0])[0], abs=0.01)
    assert film.camera(0.3)[0] < film.camera(3.0)[0]
    names = [n for n, _ in film.actors(3.5, 0.2)]
    assert "fx:drop" in names and "fx:puff" not in names


def test_retrato_animado(tmp_path):
    pytest.importorskip("moderngl")
    try:
        path = diorama.portrait(bodies.pet("robo"), tmp_path / "robo.webp", size=(60, 80))
    except AppError:
        pytest.skip("sem OpenGL 3.3 nesta máquina")
    from PIL import Image

    assert Image.open(path).n_frames > 20
