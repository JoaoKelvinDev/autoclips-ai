"""Robô do Google Flow: usa a conta da própria pessoa, numa janela visível do Edge, como ela faria à mão.

O Flow não tem API gratuita. Regras que este módulo nunca quebra:

* o login é feito pela pessoa, na janela; o app não pede nem guarda senha;
* uma geração por vez, só com os créditos que a conta já tem (nunca compra nem faz upgrade);
* antes de cada clique em "gerar", o custo mostrado na tela precisa ser o esperado (0 na imagem, 10 no clipe);
* qualquer verificação ou aviso do Google (captcha, atividade incomum, falta de crédito) PARA o trabalho:
  nada é contornado nem disfarçado.

O perfil do navegador fica em ``storage/flow_perfil`` (fora do Git). A porta de controle só existe enquanto a
janela está aberta, só neste computador, e a janela é fechada no fim.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from app.core.config import get_settings
from app.core.types import utcnow
from app.media.errors import CancelledError

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

logger = logging.getLogger(__name__)

HOME = "https://flow.google.com/"
CLIP_COST = 10  # Veo 3.1 Lite, 8 s
CLIP_SECONDS = 8
LOGIN_WAIT = 8 * 60
IMAGE_WAIT, CLIP_WAIT = 150, 330
_lock = threading.Lock()  # uma janela por vez
_signing_in = threading.Event()  # a janela aberta é para a pessoa entrar na conta

_STOP = re.compile(
    r"atividade incomum|unusual activity|tr[áa]fego incomum|unusual traffic|n[ãa]o sou um rob|captcha"
    r"|cr[ée]ditos insuficientes|n[ãa]o tem cr[ée]ditos|sem cr[ée]ditos",
    re.I,
)
_FOOTER = re.compile(r"(?i)este site é protegido por recaptcha")  # aviso legal fixo, não é um desafio
_PERCENT = re.compile(r"\b\d{1,3}\s?%")
_MEDIA = """()=>[...document.querySelectorAll('img,video')].map(e=>{const r=e.getBoundingClientRect();
  return {src:(e.currentSrc||e.src||e.poster||'').split('?')[0],x:r.x,y:r.y,w:r.width,h:r.height}})
  .filter(m=>m.w>150&&m.h>150).sort((a,b)=>a.y-b.y||a.x-b.x)"""


class FlowError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ------------------------------------------------------------------------------- estado que a tela mostra
def _profile() -> Path:
    return get_settings().storage_path / "flow_perfil"


def _status_path() -> Path:
    return get_settings().storage_path / "flow_status.json"


def edge_path() -> Path | None:
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        path = Path(os.environ.get(base) or "") / "Microsoft/Edge/Application/msedge.exe"
        if os.environ.get(base) and path.is_file():
            return path
    return None


def status() -> dict:
    """``connected`` é o que se viu na última vez que a janela abriu."""
    try:
        saved = json.loads(_status_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {
        "available": edge_path() is not None,
        "connected": bool(saved.get("connected")),
        "credits": saved.get("credits"),
        "checked_at": saved.get("checked_at"),
        "busy": _lock.locked(),
        "signing_in": _signing_in.is_set(),
        "error": saved.get("error"),
        "clip_cost": CLIP_COST,
    }


def _remember(**values: object) -> None:
    try:
        saved = json.loads(_status_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    saved.update(values, checked_at=utcnow().isoformat())
    _status_path().parent.mkdir(parents=True, exist_ok=True)
    _status_path().write_text(json.dumps(saved), encoding="utf-8")


# ------------------------------------------------------------------------------- janela
def _port() -> int | None:
    """Porta da janela do robô, se ela estiver aberta."""
    try:
        port = int((_profile() / "DevToolsActivePort").read_text(encoding="utf-8").split()[0])
        httpx.get(f"http://127.0.0.1:{port}/json/version", timeout=2, trust_env=False).raise_for_status()
    except (OSError, ValueError, IndexError, httpx.HTTPError):
        return None
    return port


def _launch() -> int:
    port = _port()
    if port:
        return port
    exe = edge_path()
    if exe is None:
        raise FlowError("no_browser", "O robô do Flow precisa do Microsoft Edge instalado neste computador.")
    profile = _profile()
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "DevToolsActivePort").unlink(missing_ok=True)
    subprocess.Popen(  # noqa: S603
        [
            str(exe),
            f"--user-data-dir={profile}",
            "--remote-debugging-port=0",  # porta sorteada, só neste computador
            "--remote-debugging-address=127.0.0.1",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-extensions",
            "--disable-features=msImplicitSignin",
            "--disable-backgrounding-occluded-windows",  # segue trabalhando atrás de outras janelas
            "--start-maximized",
            HOME,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(80):
        time.sleep(0.3)
        port = _port()
        if port:
            return port
    raise FlowError(
        "window_busy", "Não consegui abrir a janela do Flow. Feche as janelas do Flow abertas e tente de novo."
    )


@contextmanager
def session(
    shots: Path, is_cancelled: Callable[[], bool] = lambda: False, *, wait_login: float = 0
) -> Iterator[Robot]:
    """Abre a janela, entrega o robô e sempre fecha no fim."""
    try:
        from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except ImportError as exc:
        raise FlowError("no_playwright", "Falta o Playwright. Rode `uv sync` na pasta backend.") from exc
    if not _lock.acquire(blocking=False):
        raise FlowError("busy", "O robô do Flow já está trabalhando em outro vídeo. Espere ele terminar.")
    robot = None
    try:
        port = _launch()
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            try:
                context = browser.contexts[0]
                page = next((p for p in context.pages if "flow.google" in p.url), None) or context.new_page()
                page.set_default_timeout(8000)
                robot = Robot(page, shots, is_cancelled)
                robot.login(wait_login)
                yield robot
            except PlaywrightError as exc:
                logger.warning("Flow: %s", str(exc).splitlines()[0][:300])
                if robot:
                    robot.picture("erro")
                raise FlowError(
                    "screen",
                    "A tela do Flow demorou, mudou ou foi fechada. O que já ficou pronto está guardado: "
                    "tente de novo para continuar.",
                ) from exc
            finally:
                try:
                    browser.new_browser_cdp_session().send("Browser.close")
                except PlaywrightError:
                    logger.info("Flow: a janela já estava fechada")
    finally:
        _lock.release()


class Robot:
    def __init__(self, page: Page, shots: Path, is_cancelled: Callable[[], bool]) -> None:
        self.p, self.shots, self.is_cancelled = page, shots, is_cancelled

    # --- segurança ------------------------------------------------------------------------------
    def picture(self, name: str) -> None:
        """Foto da janela, para entender o que houve."""
        try:
            self.shots.mkdir(parents=True, exist_ok=True)
            self.p.screenshot(path=str(self.shots / f"{name}.png"), timeout=5000)
        except Exception:  # noqa: BLE001 - a foto é só um apoio
            logger.info("Flow: sem foto da tela")

    def check(self) -> str:
        """Para se a pessoa cancelou ou se o Google mostrou qualquer aviso. Devolve o texto da tela."""
        if self.is_cancelled():
            raise CancelledError
        text = self.p.locator("body").inner_text()
        found = _STOP.search(_FOOTER.sub("", text))
        challenge = any("bframe" in f.url and f.frame_element().is_visible() for f in self.p.frames[1:])
        if found or challenge:
            self.picture("aviso")
            _remember(error="O Google mostrou um aviso na última vez. Abra o Flow e confira.")
            raise FlowError(
                "google_warning",
                "Parei: o Google mostrou um aviso no Flow "
                f"(“{found.group(0) if found else 'verificação'}”). Abra o Flow, confira e tente mais tarde.",
            )
        return text

    def pause(self, seconds: float) -> None:
        self.p.wait_for_timeout(seconds * 1000)

    # --- conta e projeto --------------------------------------------------------------------------
    def _logged(self) -> bool:
        return "flow.google" in self.p.url and bool(
            self.p.locator("button", has_text="Novo projeto").count()
            or self.p.get_by_label("Iniciar geração").count()
        )

    def login(self, wait: float) -> None:
        if "flow.google" not in self.p.url:
            self.p.goto(HOME)
        end = time.monotonic() + max(wait, 15)
        while not self._logged():
            if self.is_cancelled():
                raise CancelledError
            if time.monotonic() > end:
                _remember(connected=False)
                raise FlowError(
                    "login", "Sua conta do Google não está conectada. Clique em “Conectar o Google Flow”."
                )
            self.pause(1)
        _remember(connected=True, error=None)

    def open_project(self, url: str | None = None) -> str:
        """Volta ao projeto do Flow deste vídeo ou cria um. Devolve o endereço."""
        if url:
            self.p.goto(url)
            try:
                self.p.get_by_label("Iniciar geração").wait_for(timeout=15000)
            except Exception:  # noqa: BLE001 - projeto apagado no Flow: começa outro
                logger.info("Flow: projeto anterior não abriu; criando outro")
            else:
                self.pause(2)
                return url
        self.p.goto(HOME)
        self.p.locator("button", has_text="Novo projeto").last.click(timeout=20000)
        self.p.wait_for_url("**/project/**", timeout=20000)
        self.p.get_by_label("Iniciar geração").wait_for(timeout=15000)
        self.pause(2)
        return self.p.url.split("?")[0]

    def credits(self) -> int | None:
        """Créditos da conta, lidos no painel do próprio Flow."""
        if "/project/" not in self.p.url:
            link = self.p.locator("a[aria-label^='Open project'], a[href*='/project/']")
            if link.count():
                link.first.click()
                self.p.wait_for_url("**/project/**", timeout=20000)
            else:
                self.open_project()
        self.p.locator("[aria-label='Detalhes da conta']").first.click(timeout=15000)
        value = None
        for _ in range(12):
            self.pause(0.5)
            found = re.search(r"([\d.]+)\s+créditos", self.p.locator("body").inner_text())
            if found:
                value = int(found.group(1).replace(".", ""))
                break
        self._dismiss()
        if value is not None:
            _remember(credits=value)
        return value

    def _dismiss(self) -> None:
        """Fecha menus e painéis abertos (o da conta só fecha com um clique fora dele)."""
        shade = self.p.locator(".cdk-overlay-backdrop-showing")
        for _ in range(4):
            if not shade.count():
                return
            self.p.mouse.click(960, 640)
            self.pause(0.6)

    # --- cartões da biblioteca --------------------------------------------------------------------
    def _top(self) -> None:
        self.p.mouse.move(900, 250)
        self.p.mouse.wheel(0, -30000)
        self.pause(0.8)

    def _title(self, name: str) -> Locator:
        return self.p.locator(f"button[aria-label={json.dumps(name)}]")

    def find(self, name: str) -> bool:
        """Rola a biblioteca até o cartão (a lista só carrega o que está à vista)."""
        self._top()
        last = None
        for _ in range(40):
            if self._title(name).count():
                self._title(name).first.evaluate("e=>e.scrollIntoView({block:'center'})")
                self.pause(0.6)
                return True
            seen = json.dumps(self.p.evaluate(_MEDIA))
            if seen == last:
                return False
            last = seen
            self.p.mouse.wheel(0, 500)
            self.pause(0.4)
        return False

    def _menu(self, box: dict, *path: str) -> None:
        """Abre o menu do cartão (só aparece com o mouse em cima) e segue as opções pedidas."""
        self.p.mouse.move(box["x"] + box["w"] / 2, box["y"] + box["h"] / 2)
        self.pause(0.6)
        index = self.p.evaluate(
            """([x,y])=>{const l=[...document.querySelectorAll("button[aria-label='Mais opções']")].map((e,i)=>{
            const r=e.getBoundingClientRect();return [Math.hypot(r.x+r.width/2-x,r.y+r.height/2-y),i]})
            .sort((a,b)=>a[0]-b[0]);return l.length&&l[0][0]<70?l[0][1]:-1}""",
            [box["x"] + 50, box["y"] + 23],
        )
        if index < 0:
            raise FlowError("screen", "Não achei o menu da imagem no Flow. Tente de novo.")
        self.p.locator("button[aria-label='Mais opções']").nth(index).click()
        self.pause(0.6)
        for label in path:
            item = self.p.locator("[role=menuitem]", has_text=label).first
            item.hover()
            self.pause(0.3)
            item.click()
            self.pause(0.6)

    def _box(self, name: str) -> dict:
        if not self.find(name):
            raise FlowError("lost", f"O item {name} não está mais no Flow.")
        title = self._title(name).first.bounding_box()
        for m in self.p.evaluate(_MEDIA):
            inside = m["x"] - 5 <= title["x"] <= m["x"] + m["w"]
            if inside and m["y"] <= title["y"] <= m["y"] + m["h"] + 10:
                return m
        raise FlowError("screen", "Não achei a imagem no Flow. Tente de novo.")

    def _rename(self, box: dict, name: str) -> None:
        self._menu(box, "Renomear")
        self.p.keyboard.press("Control+A")
        self.p.keyboard.insert_text(name)
        self.pause(0.3)
        self.p.keyboard.press("Enter")
        self._title(name).first.wait_for(timeout=8000)
        self.pause(0.5)

    def adopt(self, name: str) -> bool:
        """O item mais novo ainda sem nome nosso é o que ficou pronto quando o app caiu: recupera."""
        self._dismiss()
        self._top()
        newest = self.p.evaluate(_MEDIA)[:1]
        if not newest or self._ours(newest[0]):
            return False
        self._rename(newest[0], name)
        return True

    def _ours(self, box: dict) -> bool:
        for title in self.p.locator("button[aria-label^='AC-']").all():
            at = title.bounding_box()
            if at and box["x"] - 5 <= at["x"] <= box["x"] + box["w"] and box["y"] <= at["y"] <= box["y"] + box["h"] + 10:
                return True
        return False

    # --- geração ----------------------------------------------------------------------------------
    def _settings(self) -> None:
        if not self.p.locator("[role=radio]", has_text="Vídeo").count():
            self.p.get_by_label("Gatilho de configurações").click()
            self.pause(0.7)

    def _choose(self, label: str) -> None:
        self.p.locator("[role=radio]", has_text=label).first.click()
        self.pause(0.4)

    def _cost(self) -> int:
        self._settings()
        text = self.p.get_by_text("A geração vai usar").first.inner_text()
        found = re.search(r"usar\s+(\d+)", text)
        if not found:
            raise FlowError("cost", "Não consegui ler o custo na tela do Flow, então não gerei nada.")
        return int(found.group(1))

    def _close_settings(self) -> None:
        self.p.keyboard.press("Escape")
        self.pause(0.5)

    def _image_mode(self) -> None:
        self._settings()
        self._choose("Imagem")
        ratio = self.p.locator("button[aria-label^='Proporção']")
        if "9:16" not in ratio.inner_text():
            ratio.click()
            self.pause(0.6)
            self.p.locator("[role=menuitem],[role=option],[role=menuitemradio]", has_text="9:16").first.click()
            self.pause(0.5)
            self._settings()
        self._choose("x1")
        self._close_settings()

    def _video_mode(self) -> None:
        self._settings()
        self._choose("Vídeo")
        self._choose("9:16")
        model = self.p.get_by_label("Selecionar família de modelos")
        if "Veo 3.1 - Lite" not in model.inner_text():
            model.click()
            self.pause(0.7)
            self.p.locator("[role=menuitem]", has_text="Veo 3.1 - Lite").first.click()
            self.pause(0.9)
            self._settings()
        self._choose("x1")
        if self.p.locator("[role=radio]", has_text="8s").count():
            self._choose("8s")
        self._close_settings()

    def _clear(self) -> None:
        old = self.p.get_by_label("Apagar comando")
        if old.count() and old.first.is_visible():
            old.first.click()
            self.pause(0.6)

    def _write(self, text: str) -> None:
        self.p.locator("[role=textbox][contenteditable=true]").last.click()
        self.p.keyboard.press("Control+A")
        self.p.keyboard.press("Delete")
        self.p.keyboard.insert_text(" ".join(text.split()))
        self.pause(0.7)

    def _fire(self, expected: int, name: str, wait: float, on_progress: Callable[[float], None]) -> None:
        """Confere o custo, gera e espera. O item novo é o primeiro da biblioteca e ganha o nome pedido."""
        self.check()
        cost = self._cost()
        self._close_settings()
        if cost != expected:
            self.picture("custo")
            raise FlowError(
                "cost", f"O Flow pediu {cost} créditos em vez de {expected}; parei sem gerar nada."
            )
        self._top()
        before = {m["src"] for m in self.p.evaluate(_MEDIA)}
        self.p.get_by_label("Iniciar geração").click()
        start, quiet = time.monotonic(), 0
        self.pause(3)
        self._top()
        while time.monotonic() - start < wait:
            text = self.check()
            running = _PERCENT.search(text)
            fresh = [m for m in self.p.evaluate(_MEDIA) if m["src"] and m["src"] not in before]
            if running:
                quiet = 0
                on_progress(min(0.95, int(re.sub(r"\D", "", running.group(0))) / 100))
            elif fresh:
                self.pause(1.5)
                self._rename(fresh[0], name)
                return
            else:
                quiet += 1
                if quiet >= 12:  # ~30 s sem andamento e sem resultado: o Flow recusou ou falhou
                    break
            self.pause(2.5)
        self.picture("recusado")
        raise FlowError(
            "refused",
            "o Flow não entregou o resultado (às vezes ele recusa o pedido). Mude a fala ou peça outra "
            "versão da cena e tente de novo.",
        )

    def image(
        self, prompt: str, refs: list[str], name: str, on_progress: Callable[[float], None] = lambda _v: None
    ) -> None:
        """Imagem 9:16 (0 créditos) usando as imagens ``refs`` como referência."""
        self._dismiss()
        self._clear()
        self._image_mode()
        for ref in refs:
            self._menu(self._box(ref), "Incluir no comando")
        self._write(prompt)
        self._fire(0, name, IMAGE_WAIT, on_progress)

    def prepare_clip(self, image: str, prompt: str) -> int:
        """Deixa tudo pronto para animar a imagem e devolve o custo mostrado, sem gerar."""
        self._dismiss()
        self._clear()
        self._menu(self._box(image), "Animar")
        self.pause(1)
        self._video_mode()
        self._write(prompt)
        cost = self._cost()
        self._close_settings()
        return cost

    def clip(
        self, image: str, prompt: str, name: str, on_progress: Callable[[float], None] = lambda _v: None
    ) -> None:
        self.prepare_clip(image, prompt)
        self._fire(CLIP_COST, name, CLIP_WAIT, on_progress)

    def download(self, name: str, dest: Path, *sizes: str) -> None:
        """Baixa no primeiro tamanho de ``sizes`` que o plano da pessoa permitir."""
        from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

        for i, size in enumerate(sizes):
            self.check()
            self._dismiss()
            self._menu(self._box(name), "Fazer o download")
            try:
                with self.p.expect_download(timeout=90000) as got:
                    self.p.locator("[role=menuitem]", has_text=size).first.click()
                draft = dest.with_suffix(".parte")
                dest.parent.mkdir(parents=True, exist_ok=True)
                got.value.save_as(str(draft))
                draft.replace(dest)
                self.pause(1)
                return
            except PlaywrightError:
                if i == len(sizes) - 1:
                    raise
                logger.info("Flow: %s não baixou em %s", name, size)
                self._dismiss()


# ------------------------------------------------------------------------------- conectar
def connect() -> None:
    """Abre a janela, espera a pessoa entrar na conta, lê os créditos e fecha."""
    _remember(error=None)
    _signing_in.set()
    try:
        with session(get_settings().storage_path / "flow_fotos", wait_login=LOGIN_WAIT) as robot:
            robot.credits()
    except FlowError as exc:
        _remember(error=exc.message)
    except CancelledError:
        pass
    finally:
        _signing_in.clear()
