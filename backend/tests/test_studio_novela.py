"""Frutas realistas: história pela IA, geração no Flow com retomada, montagem, edição e próxima parte."""

import json
import subprocess
import time
from contextlib import contextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.ratelimit import create_limiter
from app.main import app
from app.media.probe import ffprobe
from app.providers.transcription.base import Segment, TranscriptResult, Word
from app.services import transcription
from app.services.studio import brick_writer, flow_robot, novela_render, service
from app.services.studio import novela_writer as writer

API = "/api/v1/animations"
_sleep = time.sleep


def story(title="O Fio da Virada", scenes=5) -> dict:
    return {
        "title": title,
        "premise": "Uma costureira é expulsa e vence.",
        "cast": [
            {"id": "Amélia", "name": "Amélia", "fruit": "pitanga", "label": "the pitanga woman", "look": "red", "voice": "a soft female voice"},
            {"id": "ivete", "name": "Ivete", "fruit": "abacaxi", "label": "the pineapple woman", "look": "gold", "voice": "a sharp female voice"},
        ],
        "scenes": [
            {
                "summary": f"Cena {i + 1}", "context": "3 meses depois" if i == 1 else "", "place": "ateliê" if i in (0, 4) else f"lugar {i}", "setting": "a shop", "action": f"action {i}",
                "left": "ivete", "right": "amelia", "sounds": "street", "mood": "tensao" if i < 2 else "festa",
                "lines": [{"who": "ivete", "text": f"Some daqui agora {i}!", "tone": "angry"}, {"who": "amelia", "text": "Você vai se arrepender!", "tone": "sad"}],
            }
            for i in range(scenes)
        ],
    }  # fmt: skip


@pytest.fixture
def client():
    create_limiter.reset()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ai(monkeypatch):
    state = {"asked": [], "down": False}

    def answer(req: httpx.Request) -> httpx.Response:
        said = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        state["asked"].append(said)
        if state["down"]:
            return httpx.Response(503)
        data = story()["scenes"][1] | {"summary": "Cena nova"} if "Reescreva UMA cena" in said else story()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]})

    monkeypatch.setattr(brick_writer.time, "sleep", lambda _s: None)
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(answer))
    return state


@pytest.fixture
def flow(monkeypatch, tmp_path):
    """Flow de mentira: guarda os itens criados, conta os créditos e pode falhar onde o teste mandar."""
    clip = tmp_path / "clipe.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=180x320:rate=24", "-f", "lavfi", "-i", "sine=frequency=300",
         "-t", "8", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True, timeout=60,
    )  # fmt: skip
    fake = SimpleNamespace(
        items=[], credits=180, images=0, clips=0, opened=0, refs={}, fail_clip=None, fail_download=False, lost=False, connected=True
    )

    class Robot:
        def check(self):
            return ""

        def open_project(self, url):
            fake.opened += 1
            return url or "https://flow.google.com/project/novo"

        def credits(self):
            return fake.credits

        def find(self, name):
            return name in fake.items

        def adopt(self, name):
            if fake.lost:
                fake.items.append(name)
                fake.lost = False
                return True
            return False

        def image(self, prompt, refs, name, tell):
            assert all(r in fake.items for r in refs)
            fake.images += 1
            fake.refs[name] = refs
            fake.items.append(name)
            tell(0.5)

        def clip(self, image, prompt, name, tell):
            assert image in fake.items
            if fake.fail_clip == fake.clips:
                fake.fail_clip = None
                raise flow_robot.FlowError("refused", "o Flow não entregou o resultado.")
            fake.clips += 1
            fake.credits -= 10
            fake.items.append(name)

        def download(self, name, dest, *sizes):
            assert name in fake.items
            if fake.fail_download and dest.suffix == ".mp4":
                fake.fail_download = False
                raise flow_robot.FlowError("screen", "A tela do Flow demorou.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.suffix == ".mp4":
                dest.write_bytes(clip.read_bytes())
            else:
                Image.new("RGB", (1530, 2720), "orange").save(dest, "JPEG")

    @contextmanager
    def session(shots, is_cancelled=lambda: False, **_kw):
        yield Robot()

    status = {"available": True, "busy": False, "checked_at": None, "error": None, "clip_cost": 10}
    monkeypatch.setattr(flow_robot, "session", session)
    monkeypatch.setattr(flow_robot, "status", lambda: {**status, "connected": fake.connected, "credits": fake.credits})

    def heard(path, **_kw):
        said = "Some daqui agora 1 Você vai se arrepender".split()
        times = [0.0, 0.5, 1.0, 1.5, 4.0, 4.5, 5.0, 5.5]
        words = [Word(t, t + 0.4, w) for t, w in zip(times, said, strict=True)]
        return TranscriptResult("pt", 1.0, [Segment(0, 0, 6, " ".join(said), words)], 8.0, "teste")

    monkeypatch.setattr(transcription, "provider_factory", lambda: SimpleNamespace(transcribe=heard))
    return fake


def _wait(client, pid: str, kind: str) -> dict:
    for _ in range(2500):
        p = client.get(f"{API}/{pid}").json()
        if p[kind]["status"] not in ("queued", "running", "rendering"):
            return p
        _sleep(0.03)
    raise AssertionError("não terminou")


def _made(client, **extra) -> dict:
    body = {"input_type": "topic", "text": "uma costureira", "visual_style": "frutas_reais", "target_duration_seconds": 30, "rights_confirmed": True}
    res = client.post(API, json={**body, **extra})
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    assert client.post(f"{API}/{pid}/script").json()["creation"]["status"] == "queued"
    return _wait(client, pid, "creation")


def _rendered(client, pid: str) -> dict:
    client.post(f"{API}/{pid}/script/approve")
    res = client.post(f"{API}/{pid}/render", json={})
    assert res.status_code in (200, 202), res.text
    return _wait(client, pid, "render")


# ------------------------------------------------------------------------------- história
def test_cria_a_historia_sem_abrir_o_flow(client, ai, flow):
    p = _made(client)
    n = p["script"]["novela"]
    assert p["title"] == "O Fio da Virada" and p["script"]["kind"] == "novela" and p["status"] == "script_ready"
    assert len(n["scenes"]) == 5 and n["credits"] == 50 and n["missing_images"] == 7 and flow.opened == 0
    assert [c["id"] for c in n["cast"]] == ["amelia", "ivete"]
    assert "exatamente 5 cenas" in ai["asked"][0]
    assert "1ª cena, INÍCIO: ANTES do problema" in ai["asked"][0]  # pedido do usuário: a história tem começo


def test_regras_do_estilo(client, ai, flow):
    body = {"input_type": "topic", "text": "x", "visual_style": "frutas_reais", "rights_confirmed": True}
    assert client.post(API, json={**body, "target_duration_seconds": 90}).json()["error"]["code"] == "invalid_duration"
    o = client.get(f"{API}/options").json()
    assert o["novela"]["credits_by_duration"] == {"30": 50, "45": 70, "60": 90}
    assert any(s["value"] == "frutas_reais" and s["available"] for s in o["styles"])


def test_ia_fora_do_ar(client, ai, flow):
    ai["down"] = True
    p = _made(client)
    assert p["creation"]["status"] == "failed" and "IA gratuita" in p["creation"]["error"] and p["script"] is None


def test_clean_poe_em_cena_quem_fala_e_descarta_o_invalido():
    raw = story(scenes=3)
    raw["scenes"][0].update(left="ninguem", right="")
    raw["scenes"][1]["lines"] = [{"who": "fantasma", "text": "oi"}]
    raw["scenes"][2].update(left="ivete", right="", mood="nada")
    raw["scenes"][2]["lines"][0]["text"] = 'Diga "sim" já'
    n = writer.clean(raw)
    assert len(n["scenes"]) == 2
    assert {n["scenes"][0]["left"], n["scenes"][0]["right"]} == {"ivete", "amelia"}
    assert n["scenes"][1]["right"] == "amelia" and n["scenes"][1]["mood"] == "tensao"
    assert n["scenes"][1]["lines"][0]["text"] == "Diga 'sim' já"  # aspas quebrariam o pedido ao Veo


@pytest.mark.parametrize(
    ("dita", "fica"),
    [("Você me roubou! CONTINUA...", "Você me roubou!"), ("Me roubou. (continua...)", "Me roubou."), ("Essa guerra continua...", "Essa guerra continua..."), ("A luta continua!", "A luta continua!")],
)
def test_continua_nao_vira_fala(dita, fica):
    raw = story(scenes=1)
    raw["scenes"][0]["lines"][1]["text"] = dita
    assert writer.clean(raw)["scenes"][0]["lines"][1]["text"] == fica


def test_imagem_sabe_se_e_mulher_ou_homem():
    """A patroa saiu com corpo de homem: o gênero só estava na voz e não chegava ao pedido da imagem."""
    raw = story()
    raw["cast"] = [
        {"id": "amelia", "name": "Amélia", "label": "the atelier owner", "look": "pink", "fruit": "pitaia", "voice": "a sharp female voice"},
        {"id": "ivete", "name": "Ivo", "label": "the investor", "look": "brown", "fruit": "coco", "gender": "homem", "voice": "deep"},
    ]  # fmt: skip
    n = writer.clean(raw)
    assert [c["gender"] for c in n["cast"]] == ["mulher", "homem"]
    p = writer.plan(n)
    assert "adult WOMAN" in p["cast"]["amelia"]["prompt"] and "adult MAN" in p["cast"]["ivete"]["prompt"]
    assert "adult WOMAN" in p["scenes"][0]["image"]["prompt"] and "adult MAN" in p["scenes"][0]["image"]["prompt"]


def test_plano_reaproveita_personagem_e_lugar():
    n = writer.clean(story())
    a = writer.plan(n)
    cast = {c["key"] for c in a["cast"].values()}
    assert set(a["scenes"][0]["image"]["refs"]) == cast
    assert a["scenes"][4]["image"]["refs"][-1] == a["scenes"][0]["image"]["key"]  # mesmo ateliê
    n["scenes"][1]["lines"][0]["text"] = "Outra fala"
    b = writer.plan(n)
    assert b["scenes"][1]["image"] == a["scenes"][1]["image"]  # mudar a fala não refaz a imagem
    assert b["scenes"][1]["clip"]["key"] != a["scenes"][1]["clip"]["key"]
    assert b["scenes"][2] == a["scenes"][2]
    assert '"Outra fala"' in b["scenes"][1]["clip"]["prompt"] and "on the left" in b["scenes"][1]["clip"]["prompt"]


# ------------------------------------------------------------------------------- geração
def test_imagens_gratis_antes_e_depois_o_video(client, ai, flow):
    pid = _made(client)["id"]
    assert client.post(f"{API}/{pid}/novela/images").status_code == 202
    p = _wait(client, pid, "creation")
    n = p["script"]["novela"]
    assert p["creation"]["status"] == "completed", p["creation"]
    assert flow.images == 7 and flow.clips == 0 and flow.credits == 180 and n["missing_images"] == 0
    res = client.get(f"{API}/{pid}/novela/image/{n['scenes'][0]['image']}")
    assert res.status_code == 200 and res.headers["content-type"] == "image/jpeg"
    assert client.get(f"{API}/{pid}/novela/image/..%2Festado").status_code == 404
    assert client.get(f"{API}/{pid}/novela/image/abc").status_code == 404

    p = _rendered(client, pid)
    assert p["render"]["status"] == "completed", p["render"]
    assert flow.images == 7 and flow.clips == 5 and flow.credits == 130
    n = p["script"]["novela"]
    assert n["credits"] == 0 and all(s["clip"] and s["problem"] is None for s in n["scenes"])
    info = ffprobe(service.jobs.animation_dir(pid) / "render" / "video.mp4")
    assert (info.width, info.height) == (1080, 1920) and info.has_audio
    # cada clipe de 8 s perde a pausa do meio e a sobra do fim
    assert 20 < info.duration_seconds < 32 and abs(info.duration_seconds - p["render"]["video_duration_seconds"]) < 0.1
    assert client.get(f"{API}/{pid}/novela/clip/{n['scenes'][0]['clip']}").headers["content-type"] == "video/mp4"


def test_falha_no_meio_nao_gasta_de_novo(client, ai, flow, monkeypatch):
    monkeypatch.setattr(novela_render, "assemble", _quick)
    pid = _made(client)["id"]
    flow.fail_clip = 2
    p = _rendered(client, pid)
    assert p["render"]["status"] == "failed" and "cena 3" in p["render"]["error"]
    assert flow.clips == 2 and p["script"]["novela"]["credits"] == 30
    assert _rendered(client, pid)["render"]["status"] == "completed"
    assert flow.clips == 5 and flow.credits == 130 and flow.images == 7


def test_clipe_pago_que_nao_baixou_e_recuperado(client, ai, flow, monkeypatch):
    monkeypatch.setattr(novela_render, "assemble", _quick)
    pid = _made(client)["id"]
    flow.fail_download = True
    assert _rendered(client, pid)["render"]["status"] == "failed" and flow.clips == 1
    assert _rendered(client, pid)["render"]["status"] == "completed" and flow.clips == 5


def test_app_que_caiu_durante_a_geracao_recupera_o_clipe(client, ai, flow, tmp_path):
    n = writer.clean(story(scenes=3))
    novela_render.generate(n, tmp_path, clips=False)
    store = novela_render.Store(tmp_path)
    store.items[writer.plan(n)["scenes"][0]["clip"]["key"]] = {"started": True}
    store.save()
    flow.lost = True  # o clipe ficou pronto no Flow, sem o nosso nome
    novela_render.generate(n, tmp_path, clips=True)
    assert flow.clips == 2 and novela_render.missing(n, tmp_path)["clips"] == 0


def test_clipe_pago_que_ja_tinha_nome_nao_e_pago_de_novo(client, ai, flow, tmp_path):
    """Caso real: o Flow terminou e gravou o nome, mas a tela travou antes de o app anotar."""
    n = writer.clean(story(scenes=3))
    novela_render.generate(n, tmp_path, clips=False)
    key = writer.plan(n)["scenes"][0]["clip"]["key"]
    store = novela_render.Store(tmp_path)
    store.items[key] = {"started": True}
    store.save()
    flow.items.append(novela_render._name(key))  # noqa: SLF001
    novela_render.generate(n, tmp_path, clips=True)
    assert flow.clips == 2 and novela_render.missing(n, tmp_path)["clips"] == 0


def test_referencia_apagada_no_flow_e_refeita(client, ai, flow, tmp_path):
    n = writer.clean(story(scenes=3))
    novela_render.generate(n, tmp_path, clips=False)
    flow.items.clear()
    novela_render.generate(n, tmp_path, clips=True)
    assert flow.clips == 3 and novela_render.missing(n, tmp_path) == {"images": 0, "clips": 0, "credits": 0}


def test_sem_credito_para_antes_de_gastar(client, ai, flow):
    flow.credits = 40
    p = _rendered(client, _made(client)["id"])
    assert p["render"]["status"] == "failed" and "precisa de 50 créditos" in p["render"]["error"]
    assert flow.clips == 0 and flow.images == 0


def test_sem_conta_conectada_nao_entra_na_fila(client, ai, flow):
    flow.connected = False
    pid = _made(client)["id"]
    assert client.post(f"{API}/{pid}/novela/images").json()["error"]["code"] == "flow_login"
    client.post(f"{API}/{pid}/script/approve")
    assert client.post(f"{API}/{pid}/render", json={}).json()["error"]["code"] == "flow_login"


def _quick(novela, folder, work_dir, **_kw):
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "video.mp4").write_bytes(b"x")
    return novela_render.sr.RenderResult(work_dir / "video.mp4", 30.0, 1080, 1920, [6.0])


# ------------------------------------------------------------------------------- edição e próxima parte
def test_editar_desfaz_a_aprovacao_e_so_refaz_o_que_mudou(client, ai, flow, monkeypatch):
    monkeypatch.setattr(novela_render, "assemble", _quick)
    pid = _made(client)["id"]
    n = _rendered(client, pid)["script"]["novela"]
    scenes = [{"source": i, "lines": s["lines"], "mood": s["mood"]} for i, s in enumerate(n["scenes"])][:4]
    scenes[1]["lines"][0]["text"] = "Nunca mais volte aqui!"
    p = client.patch(f"{API}/{pid}/novela", json={"scenes": scenes}).json()
    assert p["script_approved_at"] is None and p["scenes"] == []
    assert len(p["script"]["novela"]["scenes"]) == 4 and p["script"]["novela"]["credits"] == 10
    _rendered(client, pid)
    assert flow.clips == 6 and flow.images == 7
    vazia = [{"source": 0, "lines": [{"who": "amelia", "text": "  "}]}]
    assert client.patch(f"{API}/{pid}/novela", json={"scenes": vazia}).status_code == 422


def test_texto_de_contexto_nao_gasta_credito(client, ai, flow, monkeypatch):
    monkeypatch.setattr(novela_render, "assemble", _quick)
    pid = _made(client)["id"]
    p = _rendered(client, pid)
    assert any("sem texto de contexto" in w for w in p["script_warnings"])
    scenes = [{"source": i, "lines": s["lines"]} for i, s in enumerate(p["script"]["novela"]["scenes"])]
    scenes[0]["context"] = "Ela deu 10 anos a este ateliê."
    p = client.patch(f"{API}/{pid}/novela", json={"scenes": scenes}).json()
    n = p["script"]["novela"]
    assert n["scenes"][0]["context"] == "Ela deu 10 anos a este ateliê" and n["credits"] == 0
    assert p["script_approved_at"] is None and not any("contexto" in w for w in p["script_warnings"])
    del scenes[0]["context"]  # quem salva sem o campo não apaga o texto
    n = client.patch(f"{API}/{pid}/novela", json={"scenes": scenes}).json()["script"]["novela"]
    assert n["scenes"][0]["context"] == "Ela deu 10 anos a este ateliê"


@pytest.mark.parametrize("texto", ["Ela é a patroa", "3 meses depois, sem dinheiro para o aluguel", "Desempregada, humilhada e responsabilizada injustamente pelo desaparecimento dele"])
def test_faixa_de_contexto_cabe_na_tela(tmp_path, texto):
    novela_render._context(tmp_path / "c.png", texto, (1080, 1920))
    with Image.open(tmp_path / "c.png") as im:
        left, top, right, bottom = im.getbbox()
    assert left > 40 and right < 1040 and top > 1920 * 0.55 and bottom < 1920 * 0.78


def test_refazer_cena_com_e_sem_pedido(client, ai, flow):
    pid = _made(client)["id"]
    before = client.get(f"{API}/{pid}").json()["script"]["novela"]
    ai["asked"].clear()
    assert client.post(f"{API}/{pid}/novela/scenes/1", json={"wish": ""}).status_code == 202
    p = _wait(client, pid, "creation")
    assert not ai["asked"] and p["script"]["novela"]["scenes"][1]["lines"] == before["scenes"][1]["lines"]
    client.post(f"{API}/{pid}/novela/scenes/1", json={"wish": "na chuva"})
    p = _wait(client, pid, "creation")
    assert "na chuva" in ai["asked"][0] and p["script"]["novela"]["scenes"][1]["summary"] == "Cena nova"
    assert p["script"]["novela"]["scenes"][0] == before["scenes"][0]
    assert client.post(f"{API}/{pid}/novela/scenes/9", json={"wish": ""}).status_code == 404


def test_proxima_parte_usa_os_mesmos_personagens(client, ai, flow, monkeypatch):
    monkeypatch.setattr(novela_render, "assemble", _quick)
    pid = _made(client)["id"]
    _rendered(client, pid)
    res = client.post(f"{API}/{pid}/next-episode")
    assert res.status_code == 201, res.text
    p = _wait(client, res.json()["id"], "creation")
    n = p["script"]["novela"]
    assert n["part"] == 2 and p["title"] == "O Fio da Virada (parte 2)"
    assert "PARTE 2" in ai["asked"][-1] and all(c["image"] for c in n["cast"])  # sem gerar de novo
    store = novela_render.Store(service.jobs.animation_dir(p["id"]) / "novela")
    assert store.data["project"] == "https://flow.google.com/project/novo"


# ------------------------------------------------------------------------------- cortes e travas do robô
def _w(*spans):
    return [["a", a, b] for a, b in spans]


def test_cortes():
    scene = {"left": "a", "right": "b", "lines": [{"who": "a", "text": "um dois"}, {"who": "b", "text": "três quatro"}]}
    parts = novela_render.cuts(scene, _w((0, 0.4), (0.5, 1.0), (4.0, 4.4), (4.5, 5.0)), 8.0, False)
    assert [(round(c["a"], 1), round(c["b"], 1), c["zoom"]) for c in parts] == [(0.0, 1.3, None), (3.8, 5.6, "right")]
    # resposta rápida: nada é cortado no meio
    assert len(novela_render.cuts(scene, _w((0, 0.4), (0.5, 1.0), (1.2, 1.5), (1.6, 2.0)), 8.0, False)) == 1
    # silêncio grudado no começo da palavra seguinte
    assert len(novela_render.cuts(scene, _w((0, 0.4), (0.5, 1.0), (1.0, 4.4), (4.5, 5.0)), 8.0, False)) == 2
    assert novela_render.cuts(scene, None, 8.0, False) == [{"a": 0.0, "b": 7.9, "zoom": None}]


def test_avisa_quando_a_fala_sai_diferente():
    scene = {"lines": [{"text": "Essa barraca agora é minha!"}]}
    assert novela_render.heard_problem(scene, [["Essa", 0, 1], ["barraca", 0, 1], ["agora", 0, 1], ["é", 0, 1], ["minha", 0, 1]]) is None
    assert "banana" in novela_render.heard_problem(scene, [["banana", 0, 1], ["xyz", 0, 1]])
    assert "nada" in novela_render.heard_problem(scene, [])


class _Page:
    """O mínimo da página para as travas: o texto na tela e os cliques em "gerar"."""

    def __init__(self, text):
        self.text, self.fired, self.frames = text, 0, [None]
        self.mouse = SimpleNamespace(move=lambda *_a: None, wheel=lambda *_a: None)

    def locator(self, _css):
        return SimpleNamespace(inner_text=lambda: self.text)

    def get_by_label(self, _label):
        return SimpleNamespace(click=self._fire)

    def _fire(self):
        self.fired += 1

    def evaluate(self, *_a):
        return []

    def wait_for_timeout(self, _ms):
        pass

    def screenshot(self, **_kw):
        pass


@pytest.mark.parametrize("aviso", ["Detectamos atividade incomum", "Confirme: não sou um robô", "Créditos insuficientes"])
def test_robo_para_em_qualquer_aviso_do_google(tmp_path, aviso):
    page = _Page(aviso)
    robot = flow_robot.Robot(page, tmp_path, lambda: False)
    with pytest.raises(flow_robot.FlowError) as exc:
        robot._fire(10, "AC-x", 1, lambda _v: None)
    assert exc.value.code == "google_warning" and page.fired == 0


def test_rodape_legal_do_recaptcha_nao_e_aviso(tmp_path):
    robot = flow_robot.Robot(_Page("Este site é protegido por reCAPTCHA. A Política"), tmp_path, lambda: False)
    assert robot.check()


@pytest.mark.parametrize("custo", [0, 20, 100])
def test_robo_nao_gera_se_o_custo_mudar(tmp_path, monkeypatch, custo):
    page = _Page("tudo bem")
    robot = flow_robot.Robot(page, tmp_path, lambda: False)
    monkeypatch.setattr(robot, "_cost", lambda: custo)
    monkeypatch.setattr(robot, "_close_settings", lambda: None)
    with pytest.raises(flow_robot.FlowError) as exc:
        robot._fire(10, "AC-x", 1, lambda _v: None)
    assert exc.value.code == "cost" and page.fired == 0


def test_conta_do_flow(client, monkeypatch):
    opened = []
    monkeypatch.setattr(flow_robot, "edge_path", lambda: None)
    assert client.get("/api/v1/studio/flow").json()["available"] is False
    assert client.post("/api/v1/studio/flow/connect").status_code == 409
    monkeypatch.setattr(flow_robot, "edge_path", lambda: "edge")
    monkeypatch.setattr(flow_robot, "connect", lambda: opened.append(1))
    assert client.post("/api/v1/studio/flow/connect").status_code == 202
    _sleep(0.1)
    assert opened == [1]
