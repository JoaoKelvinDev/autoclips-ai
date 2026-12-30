"""Boneco 3D no Studio: criar em segundo plano, trocar uma parte, editar, aprovar e gerar o vídeo."""

import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.ratelimit import create_limiter
from app.main import app
from app.services.studio import brick, brick_studio, brick_writer, service
from app.services.studio import render as sr
from tests.test_studio_brick import raw

API = "/api/v1/animations"


@pytest.fixture
def client():
    create_limiter.reset()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ai(monkeypatch):
    """IA de mentira: ``fail`` guarda as palavras dos pedidos que devem falhar; ``wait`` segura a resposta."""
    state = {"fail": set(), "asked": [], "wait": 0.0, "giant": "mamifero"}
    r = raw()
    story = {
        **r,
        "title": "O Morro que Pisca",
        "premise": "Um morro abre os olhos.",
        "style": "sertão roxo",
        "setting": "praça",
        "lines": [{"who": q["who"], "text": q["text"].replace(" |", "")} for q in r["lines"]],
        "giant": {"name": "Bola", "about": "redonda", "place": "atras"},
    }

    def answer(req: httpx.Request) -> httpx.Response:
        said = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        state["asked"].append(said)
        _real_sleep(state["wait"])
        if any(w in said for w in state["fail"]):
            return httpx.Response(503)
        if "roteirista" in said:
            data = story
        elif "diretor de animação" in said:
            data = {"lines": r["lines"]}
        elif "modelador" in said:
            data = {"objects": r["objects"]}
        elif "escultor" in said:
            data = {"body": state["giant"], "color": "#8a5530", "size": 40}
        elif "figurinista" in said:
            data = {"cast": [{"id": "ze", "shirt": "#ff0000"}], "crowd": [{"id": "f1"}, {"id": "f2"}]}
        else:
            data = {"ground": {"material": "areia", "color": "#aa8855"}}
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]}
        )

    monkeypatch.setattr(brick_writer.time, "sleep", lambda _s: None)
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(answer))
    return state


def _new(client, **extra):
    body = {
        "input_type": "topic",
        "text": "um morro com olhos",
        "visual_style": "boneco_3d",
        "target_duration_seconds": 45,
        "rights_confirmed": True,
        **extra,
    }
    return client.post(API, json=body)


def _wait(client, pid: str) -> dict:
    for _ in range(400):
        p = client.get(f"{API}/{pid}").json()
        if p["creation"]["status"] not in ("queued", "running"):
            return p
        _real_sleep(0.03)
    raise AssertionError("a criação não terminou")


_real_sleep = time.sleep


def _made(client) -> dict:
    p = _new(client).json()
    assert client.post(f"{API}/{p['id']}/script").json()["creation"]["status"] == "queued"
    return _wait(client, p["id"])


def test_cria_em_segundo_plano_e_mostra_so_o_necessario(client, ai):
    p = _made(client)
    assert p["creation"]["status"] == "completed" and p["creation"]["progress"] == 100
    assert p["title"] == "O Morro que Pisca" and p["status"] == "script_ready"
    b = p["script"]["brick"]
    assert p["script"]["kind"] == "brick" and b["giant"] == "Bola" and len(b["objects"]) == 3
    assert b["cast"] == [{"id": "ze", "name": "Zé", "voice": "menino"}]
    assert "plan" not in p["script"] and len(json.dumps(p)) < 20_000  # as peças 3D não vão para a tela
    assert not (service.jobs.animation_dir(p["id"]) / "criacao").exists()


def test_proxima_historia_evita_o_tema_anterior(client, ai):
    _made(client)
    ai["asked"].clear()
    _made(client)
    first = next(q for q in ai["asked"] if "roteirista" in q)
    assert "NÃO repita" in first and "O Morro que Pisca" in first


def test_ia_fora_do_ar_nao_perde_a_historia_e_retoma(client, ai):
    ai["fail"] = {"roteirista"}
    p = _made(client)
    assert p["creation"]["status"] == "failed" and "IA gratuita" in p["creation"]["error"]
    assert p["script"] is None
    ai["fail"] = {"escultor"}
    client.post(f"{API}/{p['id']}/script")
    p = _wait(client, p["id"])
    assert p["creation"]["status"] == "completed" and p["script"]["brick"]["giant"] is None
    assert any("gigante" in n for n in p["script"]["notes"])
    ai["fail"] = set()
    assert client.post(f"{API}/{p['id']}/brick/parts/gigante", json={"wish": ""}).status_code == 202
    assert _wait(client, p["id"])["script"]["brick"]["giant"] == "Bola"


@pytest.mark.parametrize("part", sorted(brick_studio.PARTS))
def test_troca_so_a_parte_pedida(client, ai, part):
    pid = _made(client)["id"]
    before = _raw(pid)
    ai["asked"].clear()
    ai["giant"] = "polvo"
    res = client.post(f"{API}/{pid}/brick/parts/{part}", json={"wish": "mais azul"})
    assert res.status_code == 202, res.text
    p = _wait(client, pid)
    assert p["creation"]["status"] == "completed", p["creation"]
    assert all("mais azul" in q for q in ai["asked"]) and ai["asked"]
    after = _raw(pid)
    keys = {"elenco": {"cast", "crowd"}, "gigante": {"giant"}, "mundo": {"world"}, "objetos": {"objects"}}
    for k in before:
        if k not in keys.get(part, {"lines"}):
            assert after[k] == before[k], k
    if part == "gigante":
        assert after["giant"]["body"] == "polvo"


def test_falha_ao_trocar_nao_estraga_o_que_havia(client, ai):
    pid = _made(client)["id"]
    before = _raw(pid)
    ai["fail"] = {"figurinista"}
    client.post(f"{API}/{pid}/brick/parts/elenco", json={"wish": ""})
    p = _wait(client, pid)
    assert p["creation"]["status"] == "failed" and "nada foi trocado" in p["creation"]["error"]
    assert _raw(pid) == before


def test_cancelar(client, ai):
    ai["wait"] = 0.3
    p = _new(client).json()
    client.post(f"{API}/{p['id']}/script")
    assert client.post(f"{API}/{p['id']}/script").status_code == 409  # uma criação por vez
    assert client.post(f"{API}/{p['id']}/brick/cancel").status_code == 200
    p = _wait(client, p["id"])
    assert p["creation"]["status"] == "cancelled" and p["script"] is None


def test_edita_aprova_e_gera(client, ai, monkeypatch):
    p = _made(client)
    pid = p["id"]
    lines = p["script"]["brick"]["lines"]
    lines[0]["text"] = "Olha só isso | que coisa"
    lines[0]["shots"][0]["cam"] = "aereo"
    lines.append({"who": "ze", "text": "Tchau!", "shots": [], "pause": 0})
    lines.append({"who": "ze", "text": "  |  ", "shots": [], "pause": 0})
    n = len(lines) - 1
    res = client.patch(f"{API}/{pid}/brick", json={"lines": lines, "voices": {"ze": "idoso"}})
    assert res.status_code == 200, res.text
    b = res.json()["script"]["brick"]
    assert len(b["lines"]) == n and b["lines"][0]["text"] == "Olha só isso | que coisa"
    assert b["lines"][0]["shots"][0]["cam"] == "aereo" and b["cast"][0]["voice"] == "idoso"

    p = client.post(f"{API}/{pid}/script/approve").json()
    assert p["script_approved_at"] and len(p["scenes"]) == n
    assert p["scenes"][0]["narration_text"] == "Olha só isso que coisa"
    seen = {}

    def fake(script, work_dir, **kw):
        seen.update(kw, script=script)
        work_dir.mkdir(parents=True, exist_ok=True)
        (work_dir / "video.mp4").write_bytes(b"x")
        return sr.RenderResult(work_dir / "video.mp4", 12.0, 1080, 1920, [])

    monkeypatch.setattr(brick, "render", fake)
    assert client.post(f"{API}/{pid}/render", json={"music_volume": "high"}).status_code == 202
    for _ in range(100):
        r = client.get(f"{API}/{pid}").json()["render"]
        if r["status"] not in ("queued", "rendering"):
            break
        _real_sleep(0.05)
    assert r["status"] == "completed" and r["has_video"] and not r["outdated"]
    assert seen["music_gain"] == 1.5 and seen["script"]["objects"]


def test_recusas(client, ai, monkeypatch):
    assert _new(client, target_duration_seconds=90).json()["error"]["code"] == "invalid_duration"
    p = _made(client)
    pid, lines = p["id"], p["script"]["brick"]["lines"]
    patch = lambda **b: client.patch(f"{API}/{pid}/brick", json={"lines": lines, "voices": {}, **b})  # noqa: E731
    assert patch(lines=[]).status_code == 422
    assert patch(voices={"ze": "robocop"}).status_code == 422
    assert (
        patch(lines=[{"who": "ze", "text": "a | b | c", "shots": []}] * 20).json()["error"]["code"]
        == "too_long"
    )
    assert client.post(f"{API}/{pid}/brick/parts/nada", json={}).status_code == 404
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr(""))
    assert client.post(f"{API}/{pid}/script").json()["error"]["code"] == "ai_not_configured"


def test_noticia_real_nao_vira_ficcao(client):
    res = _new(client, input_type="news_cluster", news_cluster_id="x")
    assert res.status_code == 422 and res.json()["error"]["code"] == "style_is_fiction"


def test_previas_de_verdade(client, ai):
    """Usa a placa de vídeo: um quadro por plano, retrato do personagem e o gigante."""
    p = _made(client)
    base = f"{API}/{p['id']}/brick"
    res = client.get(f"{base}/shots/0/preview")
    if res.status_code == 409:
        pytest.skip("sem OpenGL 3.3")
    assert res.status_code == 200, res.text
    folder = service.jobs.animation_dir(p["id"]) / "previews"
    shots = sorted(folder.glob("plano_*.jpg"))
    assert len(shots) == sum(len(q["shots"]) for q in p["script"]["brick"]["lines"])
    assert not list(folder.glob("*.tmp"))
    assert len(Image.open(shots[0]).convert("L").resize((40, 40)).getcolors()) > 20
    assert client.get(f"{base}/shots/999/preview").status_code == 404
    assert client.get(f"{base}/cast/ze/preview").status_code == 200
    assert client.get(f"{base}/cast/ninguem/preview").status_code == 404
    assert client.get(f"{base}/giant/preview").status_code == 200
    client.post(f"{API}/{p['id']}/script/approve")
    scene = client.get(f"{API}/{p['id']}").json()["scenes"][0]
    assert client.get(f"{API}/{p['id']}/scenes/{scene['id']}/preview").status_code == 200


def _raw(pid: str) -> dict:
    from app.core.database import SessionLocal  # noqa: PLC0415

    with SessionLocal() as db:
        return service.get_project(db, pid).script_json["brick"]
