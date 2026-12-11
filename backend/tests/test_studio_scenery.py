"""Fase V-1: cenários desenhados pela IA para cada lugar da história."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.ratelimit import create_limiter
from app.main import app
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.services.studio import jobs, service
from app.services.studio import scenery as sc
from app.services.studio import story as st
from app.services.studio.storyboard import build_story_scenes
from app.studio_art import scenery as art
from app.studio_art.compose import SceneRenderer, SceneSpec

W, H = 135, 240


def _svg(extra: str = "", groups: bool = True) -> str:
    def shapes(color: str, n: int, y: int) -> str:
        return "".join(
            f'<rect x="{i * 70}" y="{y}" width="60" height="60" fill="{color}" stroke="#1B1B1B" stroke-width="8"/>'
            for i in range(n)
        )

    if not groups:
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">{shapes("#88CCEE", 14, 900)}</svg>'
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="900" viewBox="0 0 540 960">'
        f'<g id="ceu"><rect x="0" y="0" width="1080" height="1920" fill="#88CCEE"/>{shapes("#FFFFFF", 3, 100)}</g>'
        f'<g id="fundo"><rect x="0" y="1150" width="1080" height="770" fill="#7A5230"/>{shapes("#2D6A4F", 8, 800)}</g>'
        f'<g id="frente">{shapes("#40916C", 3, 1600)}</g>{extra}</svg>'
    )


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    create_limiter.reset()
    with SessionLocal() as db:
        for model in (GeneratedAsset, AnimationScene, SourceReference, AnimationProject):
            db.execute(delete(model))
        db.commit()
    for f in art.scenery_dir().iterdir():
        f.unlink()
    art._layer_images.cache_clear()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


class _Queue:
    backend_name = "fila"

    def __init__(self) -> None:
        self.items: list[tuple[str, tuple]] = []

    def enqueue(self, task: str, *args: str) -> None:
        self.items.append((task, args))


@pytest.fixture
def queue(monkeypatch: pytest.MonkeyPatch) -> _Queue:
    q = _Queue()
    monkeypatch.setattr(sc, "get_dispatcher", lambda: q)
    return q


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))


# --------------------------------------------------------------------------- SVG
def test_svg_perigoso_e_limpo() -> None:
    bad = (
        '<script>alert(1)</script><image href="http://x/y.png"/><text>oi</text>'
        '<rect onload="alert(1)" x="1" y="1" width="2" height="2" fill="url(http://evil/x)"/>'
        '<rect x="5" y="5" width="9" height="9" fill="url(#g1)"/>'
        '<use href="https://x/y#z"/>'
    )
    clean = art.sanitize_svg("Aqui está:\n```svg\n" + _svg(bad) + "\n```")
    for proibido in ("script", "image", "<text", "onload", "http://evil", "<use", "https://x"):
        assert proibido not in clean
    assert 'fill="url(#g1)"' in clean
    assert 'viewBox="0 0 1080 1920"' in clean and 'width="500"' not in clean


@pytest.mark.parametrize(
    ("text", "motivo"),
    [
        (_svg()[:-200], "cortado"),
        (_svg('<!ENTITY x "y">'), "DTD"),
        ('<svg xmlns="http://www.w3.org/2000/svg"><rect x="1"/></svg>', "vazio"),
        ("sem desenho nenhum", "cortado"),
    ],
)
def test_svg_invalido_e_recusado(text: str, motivo: str) -> None:
    with pytest.raises(art.SceneryError, match=motivo):
        art.sanitize_svg(text)


def test_camadas_separadas() -> None:
    layers = art.split_layers(art.sanitize_svg(_svg()))
    assert set(layers) == {"ceu", "fundo", "frente"}
    sem_grupos = art.split_layers(art.sanitize_svg(_svg(groups=False)))
    assert set(sem_grupos) == {"fundo"}  # o que está solto vai para o fundo


def test_chave_do_desenho_estavel() -> None:
    a = art.art_key("Uma floresta densa ao entardecer.")
    assert a == art.art_key("  uma floresta   densa ao entardecer. ")
    assert a != art.art_key("Uma floresta densa ao entardecer.", 1)
    assert art.parse_scene_key(art.scene_key(a, "night", "rain")) == (a, "night", "rain")
    assert art.parse_scene_key("gen:../../etc:day:clear") is None


def _save_art(description: str = "Floresta densa", variant: int = 0) -> str:
    key = art.art_key(description, variant)
    art.art_path(key).write_text(art.sanitize_svg(_svg()), encoding="utf-8")
    return key


def _brightness(img) -> int:  # noqa: ANN001
    return sum(img.convert("RGB").resize((1, 1)).getpixel((0, 0)))


def test_cenario_com_hora_e_clima() -> None:
    key = _save_art()
    day = art.scenery_location(art.scene_key(key), W, H)
    night = art.scenery_location(art.scene_key(key, "night"), W, H)
    rain = art.scenery_location(art.scene_key(key, "day", "rain"), W, H)
    assert day is not None and night is not None and rain is not None
    assert [round(x.parallax, 2) for x in day.layers] == [0.15, 0.55, 1.0]
    d = day.finish(day.frame(1.0), 1.0)
    n = night.finish(night.frame(1.0), 1.0)
    assert _brightness(n) < _brightness(d)
    assert rain.frame(0.3).tobytes() != rain.frame(0.6).tobytes()  # a chuva cai
    assert art.scenery_location(art.scene_key("0" * 16), W, H) is None  # sem desenho


def test_compositor_usa_o_cenario_desenhado() -> None:
    key = _save_art()
    scene = {
        "layout": "dialogue",
        "narration_text": "Que floresta escura.",
        "asset_requirements": ["character:woman", "speaker:left"],
        "theme": art.scene_key(key, "sunset"),
    }
    spec = SceneSpec.from_scene(scene, duration=2)
    assert spec.theme == art.scene_key(key, "sunset")
    r = SceneRenderer(spec, W, H)
    assert r.location is not None and r.frame(0.5).size == (W, H)


# --------------------------------------------------------------------------- história
def _story() -> dict:
    return {
        "series": "Trilha",
        "episode": None,
        "cast": [{"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"}],
        "narrator_voice": "edge-thalita",
        "places": [
            {"id": "l1", "name": "Floresta", "description": "Floresta densa ao entardecer, trilha de terra."},
            {"id": "l2", "name": "Quarto da Ana", "description": "Quarto com cama, escrivaninha e pôsteres."},
        ],
        "beats": [
            {
                "place": "l1",
                "time": "sunset",
                "location": "medieval/forest",
                "lines": [{"speaker": "ana", "text": "Preciso achar o caminho."}],
            },
            {
                "place": "l2",
                "time": "night",
                "weather": "rain",
                "location": "city/home_night",
                "lines": [{"speaker": "ana", "text": "Finalmente em casa."}],
            },
        ],
    }


def test_lugares_validados() -> None:
    clean = st.normalize_story(_story())
    assert [p["id"] for p in clean["places"]] == ["l1", "l2"]
    assert clean["beats"][1] | {"lines": []} == {
        "id": "c2",
        "location": "city/home_night",
        "lines": [],
        "time": "night",
        "weather": "rain",
        "place": "l2",
    }
    s = _story()
    s["beats"][0]["place"] = "l9"
    with pytest.raises(AppError, match="não existe"):
        st.normalize_story(s)
    s = _story()
    s["beats"][0]["time"] = "madrugada"
    with pytest.raises(AppError, match="hora ou clima"):
        st.normalize_story(s)
    s = _story()
    s["places"][0]["description"] = ""
    with pytest.raises(AppError, match="descrição"):
        st.normalize_story(s)


def test_cena_leva_lugar_hora_e_clima() -> None:
    scenes = build_story_scenes(st.normalize_story(_story()))
    assets = dict(a.split(":", 1) for a in scenes[1]["asset_requirements"])
    assert assets["place"] == "l2" and assets["time"] == "night" and assets["weather"] == "rain"
    assert assets["location"] == "city/home_night"  # reserva


def test_ampliacao_mantem_os_lugares() -> None:
    old = st.normalize_story(_story())
    old["places"][0]["variant"] = 2  # o usuário pediu outro desenho
    data = {
        "cast": [{"key": "ana", "name": "Ana", "character": "woman", "gender": "f"}],
        "places": [
            {"id": "l1", "name": "Mata", "description": "A IA tentou mudar a descrição."},
            {"id": "l3", "name": "Cozinha", "description": "Cozinha simples com fogão e geladeira."},
        ],
        "beats": [
            {"place": "l3", "time": "day", "weather": "clear", "location": "city/home", "lines": []},
            {"place": "l7", "time": "day", "weather": "clear", "location": "city/home", "lines": []},
        ],
    }
    out = st._from_gemini(data, 0, keep=old)
    assert [p["id"] for p in out["places"]] == ["l1", "l2", "l3"]
    assert out["places"][0]["description"] == old["places"][0]["description"]
    assert out["places"][0]["variant"] == 2
    assert out["beats"][1]["place"] is None  # lugar inexistente: fica só o cenário pronto


# --------------------------------------------------------------------------- job e API
def _project(client: TestClient) -> str:
    p = client.post(
        "/api/v1/animations",
        json={
            "input_type": "text",
            "text": "Ana se perde na floresta e volta para casa.",
            "objective": "story",
            "rights_confirmed": True,
        },
    ).json()
    client.post(f"/api/v1/animations/{p['id']}/script")
    return p["id"]


def test_fluxo_dos_cenarios(
    client: TestClient, queue: _Queue, ai: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = _project(client)
    p = client.patch(f"/api/v1/animations/{pid}/story", json={"story": _story()}).json()
    assert [x["status"] for x in p["places"]] == ["pending", "pending"]
    assert queue.items == [(sc.SCENERY_TASK, (pid,))]  # salvar já pede os desenhos
    assert client.get(f"/api/v1/animations/{pid}/places/l1/preview").status_code == 404

    pedidos = []

    def desenha(name: str, description: str, **_kw: object) -> str:
        pedidos.append(name)
        if name == "Quarto da Ana":
            raise art.SceneryError("o desenho veio cortado")
        return art.sanitize_svg(_svg())

    monkeypatch.setattr(sc, "draw_place", desenha)
    sc.run_scenery(pid)
    p = client.get(f"/api/v1/animations/{pid}").json()
    assert pedidos == ["Floresta", "Quarto da Ana"]
    assert [x["status"] for x in p["places"]] == ["ready", "failed"]
    assert "cortado" in p["places"][1]["error"]
    res = client.get(f"/api/v1/animations/{pid}/places/l1/preview")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"

    # storyboard: a floresta usa o desenho; o quarto (falhou) usa o cenário pronto
    client.post(f"/api/v1/animations/{pid}/script/approve")
    p = client.post(f"/api/v1/animations/{pid}/storyboard").json()
    with SessionLocal() as db:
        themes = jobs.scene_themes(service.get_project(db, pid))
    assert themes[0].startswith("gen:") and themes[0].endswith(":sunset:clear")
    assert themes[1] == "city/home_night"
    assert p["scenes"][0]["location"] == "Cenário desenhado"

    # tentar de novo limpa a falha; o quarto agora sai
    queue.items.clear()
    monkeypatch.setattr(sc, "draw_place", lambda name, description, **_kw: art.sanitize_svg(_svg()))
    p = client.post(f"/api/v1/animations/{pid}/scenery").json()
    assert p["places"][1]["status"] == "pending" and queue.items
    sc.run_scenery(pid)
    with SessionLocal() as db:
        themes = jobs.scene_themes(service.get_project(db, pid))
    assert themes[1].endswith(":night:rain_in")  # quarto (lugar fechado): a chuva fica lá fora

    # "gerar outro": nova variação, cenas desatualizadas, desenho novo na fila
    queue.items.clear()
    p = client.post(f"/api/v1/animations/{pid}/places/l1/redraw").json()
    assert p["places"][0]["status"] == "pending" and queue.items
    assert {s["render_status"] for s in p["scenes"]} == {"pending"}
    assert client.get(f"/api/v1/animations/{pid}").json()["script"]["story"]["places"][0]["variant"] == 1


def test_sem_ia_nao_desenha(client: TestClient, queue: _Queue) -> None:
    pid = _project(client)
    p = client.patch(f"/api/v1/animations/{pid}/story", json={"story": _story()}).json()
    assert queue.items == [] and [x["status"] for x in p["places"]] == ["pending", "pending"]
    res = client.post(f"/api/v1/animations/{pid}/scenery")
    assert res.status_code == 409 and res.json()["error"]["code"] == "ai_not_configured"


def test_mesmo_desenho_e_reaproveitado(ai: None, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = []

    def desenha(name: str, description: str, **_kw: object) -> str:
        chamadas.append(name)
        return art.sanitize_svg(_svg())

    monkeypatch.setattr(sc, "draw_place", desenha)
    place = {"id": "l1", "name": "Floresta", "description": "Floresta densa ao entardecer."}
    assert sc.ensure_place(place) and sc.ensure_place(dict(place, id="l9"))
    assert chamadas == ["Floresta"]  # mesma descrição = mesmo arquivo


def test_desenho_pede_tres_camadas_e_espaco_livre() -> None:
    prompt = sc.draw_prompt("Padaria", "Balcão com pães.")
    assert 'id="ceu"' in prompt and 'id="fundo"' in prompt and 'id="frente"' in prompt
    assert "SEM pessoas" in prompt and "Padaria. Balcão com pães." in prompt


def test_dtd_fora_do_svg_e_descartado() -> None:
    clean = art.sanitize_svg('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "y">]>' + _svg())
    assert "DOCTYPE" not in clean and "ENTITY" not in clean


@pytest.mark.parametrize(
    ("nome", "descricao", "fechado"),
    [
        ("Quarto da Lia", "", True),
        ("Sala do Theo", "", True),
        ("Floresta e Cabana", "Uma cabana abandonada.", False),
        ("Rua do Bairro", "", False),
        ("Esconderijo", "Um quarto escuro no sótão. Há caixas.", True),
        ("Esconderijo", "Uma clareira na floresta.", False),
        ("Café 24h", "Café moderno com luzes neon, durante a madrugada chuvosa.", True),
        ("Laboratório secreto", "", True),
        ("Cafezal da fazenda", "", False),
    ],
)
def test_lugar_fechado(nome: str, descricao: str, fechado: bool) -> None:
    assert art.is_indoor(nome, descricao) is fechado


def test_chuva_em_lugar_fechado_nao_cai_na_cena() -> None:
    key = _save_art()
    fora = art.scenery_location(art.scene_key(key, "night", "rain"), W, H)
    dentro = art.scenery_location(art.scene_key(key, "night", "rain_in"), W, H)
    assert fora is not None and dentro is not None
    assert len(fora.effects) == len(dentro.effects) + 1  # só o efeito dos pingos sai
    assert dentro.post is not None and dentro.tint == fora.tint  # relâmpago e luz de tempo fechado ficam
