"""Cliente do Gemini: modelo reserva quando o principal está sobrecarregado (sem internet nos testes)."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.providers import gemini_client as gc
from app.services.studio import script as sc


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", SecretStr("k"))
    monkeypatch.setattr(s, "gemini_model", "principal")
    monkeypatch.setattr(s, "gemini_fallback_models", "reserva-1, reserva-2")
    gc._cooling.clear()


def _ok(text: str) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_sobrecarga_e_tempo_esgotado_passam_para_o_reserva() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        model = req.url.path.split("/")[-1].split(":")[0]
        seen.append(model)
        if model == "principal":
            return httpx.Response(503, json={"error": {"code": 503}})
        if model == "reserva-1":
            raise httpx.ReadTimeout("lento", request=req)
        return _ok("ok")

    assert gc.generate_text({}, httpx.MockTransport(handler)) == ("ok", "reserva-2")
    assert seen == ["principal", "reserva-1", "reserva-2"]


def test_chave_recusada_nao_tenta_outros_modelos() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.path)
        return httpx.Response(403, json={})

    with pytest.raises(gc.GeminiError) as exc:
        gc.generate_text({}, httpx.MockTransport(handler))
    assert exc.value.kind == "auth" and len(seen) == 1


def test_cota_em_todos_os_modelos() -> None:
    with pytest.raises(gc.GeminiError) as exc:
        gc.generate_text({}, httpx.MockTransport(lambda r: httpx.Response(429, json={})))
    assert exc.value.kind == "quota"


def test_modelos_sem_repeticao() -> None:
    get_settings().gemini_fallback_models = "principal,reserva-1"
    assert gc.models() == ["principal", "reserva-1"]


def test_roteiro_so_do_tema_usa_regras_de_conteudo_explicativo() -> None:
    prompts: list[str] = []
    reply = {
        "title": "Senhas fortes",
        "blocks": [
            {
                "role": "hook",
                "narration": "Sua senha é fácil de adivinhar?",
                "claims": [{"text": "senhas curtas são fracas", "source_ids": []}],
            },
            {"role": "closing", "narration": "E você, já trocou a sua?", "claims": []},
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        prompts.append(json.loads(req.content)["contents"][0]["parts"][0]["text"])
        return _ok(json.dumps(reply))

    src = sc.SourceInfo("S1", "user_text", "Senhas fortes", None, None, None, None, {})
    out = sc.gemini_script(
        title="Senhas fortes",
        objective="explain",
        tone="neutral",
        target_seconds=30,
        sources=[src],
        user_text=None,
        transport=httpx.MockTransport(handler),
        topic_only=True,
    )
    assert "só o tema" in prompts[0] and "Fontes:" not in prompts[0]
    assert out["model"] == "principal" and out["blocks"][0]["claims"][0]["confidence"] == "unverified"
    assert any("só do tema" in n for n in out["notes"]) and not any(
        n.startswith("Bloco ") for n in out["notes"]
    )


def test_modelo_que_falhou_fica_em_espera_e_vai_para_o_fim() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        model = req.url.path.split("/")[-1].split(":")[0]
        seen.append(model)
        return httpx.Response(503, json={}) if model == "principal" else _ok("ok")

    gc.generate_text({}, httpx.MockTransport(handler))
    gc.generate_text({}, httpx.MockTransport(handler))
    # 2ª chamada: o principal (em espera) nem é tentado, porque o reserva respondeu antes
    assert seen == ["principal", "reserva-1", "reserva-1"]
