"""Roteirista do estilo "Frutas realistas": a IA escreve a novelinha e descreve cada cena para o Google Flow.

Aprendido com o usuário: a história precisa de um INÍCIO. A 1ª cena mostra a vida e o laço dos personagens
antes do problema, a injustiça acontece na tela na 2ª, e só depois vem a volta por cima. Só há diálogo (sem
narrador), cada cena tem 1 ou 2 falas curtas e o último plano deixa um gancho. Os textos para os
geradores de imagem e de vídeo são em inglês; as falas, em português.
"""

from __future__ import annotations

import hashlib
import json
import re

import httpx

from app.providers.gemini_client import GeminiError
from app.services.studio.brick_writer import _a, _e, _o, _rows, ask
from app.studio_art.brick.spec import slug

MAX_SCENES, MAX_CAST = 9, 4
SCENE_SECONDS = 6.4  # o que sobra de um clipe de 8 s depois de cortar as pausas
MAX_WORDS = 18  # por cena: mais que isso não cabe no clipe
MAX_CONTEXT = 60  # letras do texto de contexto na tela
MOODS = {
    "tensao": "conflito, ameaça",
    "emocao": "tristeza, saudade, superação",
    "misterio": "segredo, descoberta",
    "travesso": "humor",
    "festa": "alegria, vitória",
    "sertao": "roça, nordeste",
}
_S = {"type": "STRING"}
# o aviso da tela, que não é fala: em maiúsculas ou solto depois de uma frase já terminada
_TAIL = re.compile(r"(?:\W*\bCONTINUA\b|(?<=[.!?…])\s*[(\[]?(?i:continua)\s*(?:\.{2,}|…))\W*$")
GENDERS = {"mulher": "woman", "homem": "man", "menina": "girl", "menino": "boy"}
_BODY = {
    "woman": "an adult WOMAN with a clearly feminine face, long eyelashes and a feminine body",
    "man": "an adult MAN with a clearly masculine face and a masculine body",
    "girl": "a young GIRL, a child, with a clearly girlish face",
    "boy": "a young BOY, a child, with a clearly boyish face",
}
_CAST = _o(
    "id name gender fruit label look voice",
    **dict.fromkeys(("id", "name", "fruit", "label", "look", "voice"), _S),
    gender=_e(GENDERS),
)
_SCENE = _o(
    "summary context place setting action left lines sounds mood",
    **dict.fromkeys(("summary", "context", "place", "setting", "action", "left", "right", "sounds"), _S),
    mood=_e(MOODS),
    lines=_a(_o("who text tone", who=_S, text=_S, tone=_S), 1),
)

_FRUIT_SKIN = (
    "The arms and hands of every character have the color and skin texture of their own fruit, never human skin. "
    "Highly detailed real fruit skin, expressive human-like eyes, eyebrows and mouth. "
)
_CLEAN = "No text, no letters, no logos, no watermark."
_ACTING = (
    " Only the character who is speaking moves the mouth, the others keep the mouth closed and react with facial "
    "expressions. Hands never cover the mouths. Accurate lip sync, dramatic facial expressions, natural acting, slow "
    "camera push-in. No music, no subtitles, no on-screen text."
)

_RULES = f"""COMO É A NOVELINHA
- Os personagens são FRUTAS REALISTAS com corpo de gente e roupa de gente, num mundo só de frutas, em lugares bem brasileiros.
- A HISTÓRIA TEM INÍCIO, MEIO E FIM, nesta ordem, sem pular para o meio:
  1ª cena, INÍCIO: ANTES do problema. Mostra quem são, o laço entre eles (mãe e filho, patroa e empregada, sócios, irmãs) e o que a pessoa ama ou sonha, com o objeto que move a história já na mão dela. Ainda não há briga, mas a fala ou o texto na tela já deixa a suspeita de que algo vai dar errado, para ninguém parar de assistir.
  2ª cena, O PROBLEMA: a traição ou injustiça ACONTECE na tela, feita por alguém que já apareceu ou foi citado na 1ª. Ninguém pode precisar adivinhar o que houve.
  Cenas do meio: o que a pessoa perde, o que ela decide fazer e a virada que nasce do objeto ou segredo da 1ª cena.
  Última cena: o reencontro com quem fez o mal, parando no ponto mais tenso (o app escreve "CONTINUA..." na tela; nunca ponha isso numa fala).
- CONTEXTO É O QUE PRENDE. Quem nunca viu esses personagens precisa entender quem é quem na 1ª cena, e na 2ª o que foi feito de errado e o que a vítima perde com isso.
- Uma história só, puxada por UM objeto, segredo ou promessa que aparece na 1ª cena, volta no meio e decide o final (a receita, o caderno, a carta, a aliança). Cada cena acontece POR CAUSA da anterior: entre duas cenas tem de caber "por isso" ou "mas", nunca "e depois".
- O ajudante não surge do nada: ele tem um motivo ligado ao conflito. A vitória precisa ser merecida pelo que a pessoa fez nas cenas anteriores.
- As falas carregam informação concreta (o que, de quem, há quanto tempo). Evite frase vaga que serve para qualquer história, como "meu sonho se realizou" ou "você vai se arrepender".
- Só diálogo, sem narrador. Cada cena tem 1 ou 2 falas, de personagens que aparecem nela. Cada fala tem de 3 a 9 palavras; a cena toda, no máximo {MAX_WORDS - 2}.
- Fala de novela: português do Brasil falado, direto e emocional, com concordância certa. Quem não viu a cena anterior precisa entender.
- Para toda a família: sem palavrão, sangue, violência, romance adulto, marca, pessoa real, política ou religião.

CAMPOS DA CENA
summary = o que acontece, em português, 1 frase. context = texto curto que aparece na tela no começo da cena, em português, de 3 a 8 palavras, sem ponto final: diz o que a imagem e as falas não mostram (a relação, o tempo que passou, o que está em jogo), sem repetir a fala. Na 1ª cena apresenta a pessoa e planta a suspeita, como "Cida confiava na patroa como numa irmã"; nas outras, a ponte, como "3 meses depois, sem dinheiro para o aluguel". place = id curto do lugar; use o MESMO id quando a história volta ao mesmo lugar.
setting (em inglês) = o lugar, a hora, o clima e a luz. action (em inglês) = pose, expressão e gesto de cada personagem no PRIMEIRO instante da cena, os objetos importantes e a roupa, quando mudou: se alguém troca de roupa, repita a roupa nova no action de TODAS as cenas seguintes em que ela continua valendo. Use sempre o label do personagem, nunca o nome. Os figurantes são frutas.
left = id de quem está à esquerda; right = id de quem está à direita, ou vazio se só houver um personagem. No máximo 2 em primeiro plano.
lines = who (id), text (em português), tone (em inglês, a emoção da voz nesta fala). sounds (em inglês) = som ambiente, sem música.
mood (trilha): {"; ".join(f"{k} = {v}" for k, v in MOODS.items())}."""

_CAST_RULES = """cast: id (sem acento), name (nome brasileiro), gender (combinando com o nome, as falas e a voz), fruit (a fruta, em português), label (em inglês, como "the mango man" ou "the strawberry woman", diferente para cada um), look (em inglês: a fruta, as cores, os olhos, as sobrancelhas, um detalhe marcante e a roupa completa) e voice (em inglês: gênero, idade e timbre, como "a deep arrogant male voice"). Frutas bem diferentes entre si na cor e na forma."""


def scene_count(seconds: int) -> int:
    return max(4, min(MAX_SCENES, round(seconds / SCENE_SECONDS)))


def _text(value: object, limit: int) -> str:
    return " ".join(str(value or "").replace('"', "'").split())[:limit]


def _spoken(value: object) -> str:
    text = _text(value, 160)
    found = _TAIL.search(text)
    if not found:
        return text
    kept = text[: found.start()].rstrip()
    return kept + (text[len(kept)] if text[len(kept) :][:1] in ("!", "?", ".") else "")


def _gender(c: dict) -> str:
    """Mulher, homem, menina ou menino; sem o campo, vale o que a voz ou o rótulo dizem."""
    if c.get("gender") in GENDERS:
        return c["gender"]
    said = f"{c.get('label') or ''} {c.get('voice') or ''}".lower()
    for word, gender in (("girl", "menina"), ("boy", "menino"), ("woman|female|lady", "mulher"), ("man|male", "homem")):
        if re.search(rf"\b(?:{word})\b", said):
            return gender
    return ""


def clean(raw: dict) -> dict:
    """Só o que o robô e a tela sabem usar. Nada inválido passa daqui."""
    cast: list[dict] = []
    for c in _rows(raw, "cast")[: MAX_CAST * 2]:
        key = slug(c.get("id")) or slug(c.get("name"))
        if not key or any(key == x["id"] for x in cast) or len(cast) == MAX_CAST:
            continue
        cast.append(
            {
                "id": key,
                "name": _text(c.get("name") or c.get("id"), 40),
                "gender": _gender(c),
                "fruit": _text(c.get("fruit"), 40),
                "label": _text(c.get("label") or f"the {key} character", 60),
                "look": _text(c.get("look"), 700),
                "voice": _text(c.get("voice") or "a natural voice", 160),
            }
        )
    ids = {c["id"] for c in cast}
    scenes = []
    for s in _rows(raw, "scenes")[:MAX_SCENES]:
        lines = [
            {"who": slug(q.get("who")), "text": _spoken(q.get("text")), "tone": _text(q.get("tone"), 120)}
            for q in _rows(s, "lines")
        ]
        lines = [q for q in lines if q["who"] in ids and q["text"]][:2]
        if not lines:
            continue
        left, right = slug(s.get("left")), slug(s.get("right"))
        shown = [x for x in dict.fromkeys((left, right)) if x in ids]
        for q in lines:  # quem fala precisa aparecer
            if q["who"] not in shown:
                shown = [*shown, q["who"]] if len(shown) < 2 else shown
        lines = [q for q in lines if q["who"] in shown]
        if not lines:
            continue
        scenes.append(
            {
                "summary": _text(s.get("summary"), 300),
                "context": _text(s.get("context"), MAX_CONTEXT + 30).rstrip("."),
                "place": slug(s.get("place")) or f"lugar_{len(scenes)}",
                "setting": _text(s.get("setting"), 700),
                "action": _text(s.get("action"), 1200),
                "left": shown[0],
                "right": shown[1] if len(shown) > 1 else "",
                "lines": lines,
                "sounds": _text(s.get("sounds"), 200),
                "mood": s["mood"] if s.get("mood") in MOODS else "tensao",
                "take": max(0, int(s.get("take") or 0)),
            }
        )
    return {
        "title": _text(raw.get("title"), 150),
        "premise": _text(raw.get("premise"), 800),
        "part": max(1, int(raw.get("part") or 1)),
        "cast": cast,
        "scenes": scenes,
    }


# ------------------------------------------------------------------------------- história
def write(
    idea: str,
    *,
    seconds: int = 30,
    avoid: list[str] | None = None,
    previous: dict | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    n = scene_count(seconds)
    skip = f"\nNÃO repita estas histórias: {'; '.join(avoid)}." if avoid else ""
    before = ""
    if previous:
        talk = "\n".join(
            f"Cena {i + 1} ({s['summary']}): " + " / ".join(f"{q['who']}: {q['text']}" for q in s["lines"])
            for i, s in enumerate(previous["scenes"])
        )
        cast = json.dumps(previous["cast"], ensure_ascii=False)
        before = f"""
ESTA É A PARTE {previous["part"] + 1} (aqui o INÍCIO já foi contado: a 1ª cena retoma o gancho, e o texto na tela dela lembra em poucas palavras o que aconteceu) de "{previous["title"]}". Continue exatamente de onde parou, resolva o gancho e crie outro no fim. Use os MESMOS personagens, com os mesmos id, label, look e voice; pode entrar no máximo um novo.
PERSONAGENS: {cast}
PARTE ANTERIOR:
{talk}"""
    prompt = f"""Você é roteirista de novelinhas virais do TikTok com frutas realistas.
PEDIDO DA PESSOA: {idea.strip()[:6000] or "invente uma história"}
Se o pedido já for uma história, mantenha os fatos e os nomes dela. Se for só um tema, invente.{skip}{before}

{_RULES}

{_CAST_RULES}
Crie de 2 a {MAX_CAST} personagens e exatamente {n} cenas. title = título curto e forte, sem "parte". premise = a história em 2 frases.
Releia antes de responder como quem nunca viu a história: a 1ª cena mostra a vida ANTES do problema? O problema acontece na tela? Dá para entender quem é quem e por que cada cena acontece? Se não, reescreva. Cada cena precisa fazer sentido sozinha, as falas precisam soar naturais em voz alta e o começo precisa prender."""
    schema = _o("title premise cast scenes", title=_S, premise=_S, cast=_a(_CAST, 2), scenes=_a(_SCENE, n))
    data = ask(
        prompt, schema, 1.0, transport, think=True, enough=lambda d: len(clean(d)["scenes"]) >= max(3, n - 1)
    )
    if previous:  # a mesma aparência gera a mesma imagem de referência
        same = {c["id"]: c for c in previous["cast"]}
        data["cast"] = [same.get(slug(c.get("id")), c) for c in _rows(data, "cast")]
        data["title"], data["part"] = previous["title"], previous["part"] + 1
    novela = clean(data)
    novela["scenes"] = novela["scenes"][:n]
    return novela


def redo_scene(novela: dict, index: int, wish: str, transport: httpx.BaseTransport | None = None) -> dict:
    """Outra versão de uma cena. Sem pedido, o texto fica igual e só o sorteio do Flow muda."""
    scene = novela["scenes"][index]
    if wish:
        others = "\n".join(
            f"{i + 1}. {s['summary']} " + " / ".join(f"{q['who']}: {q['text']}" for q in s["lines"])
            for i, s in enumerate(novela["scenes"])
        )
        prompt = f"""Você é roteirista de novelinhas virais do TikTok com frutas realistas. Reescreva UMA cena, mudando só o que a pessoa pediu.
PEDIDO: {wish[:600]}
HISTÓRIA "{novela["title"]}": {novela["premise"]}
PERSONAGENS: {json.dumps(novela["cast"], ensure_ascii=False)}
CENAS:
{others}
CENA {index + 1}, QUE VAI MUDAR: {json.dumps({k: v for k, v in scene.items() if k != "take"}, ensure_ascii=False)}

{_RULES}"""
        data = ask(prompt, _SCENE, 0.8, transport, enough=lambda d: bool(clean({**novela, "scenes": [d]})["scenes"]))
        new = clean({**novela, "scenes": [data]})["scenes"]
        if not new:
            raise GeminiError("bad_response", "cena vazia")
        scene = {**new[0], "take": scene["take"]}
    scenes = list(novela["scenes"])
    scenes[index] = {**scene, "take": scene["take"] + 1}
    return {**novela, "scenes": scenes}


# ------------------------------------------------------------------------------- pedidos ao Flow
def _key(kind: str, *parts: object) -> str:
    return hashlib.sha256(json.dumps([kind, *parts], ensure_ascii=False).encode()).hexdigest()[:10]


def plan(novela: dict) -> dict:
    """Tudo o que precisa existir no Flow, com uma chave pelo conteúdo: o que não mudou não é gerado de novo."""
    cast = {}
    body = {c["id"]: _BODY.get(GENDERS.get(_gender(c), ""), "a humanoid character") for c in novela["cast"]}
    for c in novela["cast"]:
        prompt = (
            "Photorealistic cinematic 3D character portrait, vertical 9:16. One single humanoid fruit character, "
            f"full body, standing, facing the camera, calm expression: {c['label']}, {body[c['id']]}, {c['look'].rstrip('.')}. "
            f"The head is a real {c['fruit']}. {_FRUIT_SKIN}Plain light grey studio background. {_CLEAN}"
        )
        cast[c["id"]] = {"key": _key("rosto", prompt), "prompt": prompt, "refs": []}
    people = {c["id"]: c for c in novela["cast"]}
    scenes, places = [], {}
    for s in novela["scenes"]:
        shown = [x for x in (s["left"], s["right"]) if x]
        refs = [cast[x]["key"] for x in shown]
        known = places.get(s["place"])
        where = s["setting"] + (" Same place as in the last reference image." if known else "")
        who = "; ".join(f"{people[x]['label']} ({body[x]}, {people[x]['look'].rstrip('.')})" for x in shown)
        sides = (
            f"On the LEFT: {people[shown[0]]['label']}. On the RIGHT: {people[shown[1]]['label']}. "
            if len(shown) > 1
            else f"Only {people[shown[0]]['label']} is in the foreground. "
        )
        image = (
            "Photorealistic cinematic 3D character scene, vertical 9:16. Keep the exact same characters from the "
            f"reference images: {who}. {_FRUIT_SKIN}Every person in the background is also a humanoid fruit, there "
            f"are no humans. PLACE: {where} SCENE: {s['action']} {sides}Medium shot, faces clearly visible in the "
            f"upper half, shallow depth of field, dramatic movie lighting. {_CLEAN}"
        )
        image_refs = refs + ([known] if known else [])
        image_key = _key("cena", image, image_refs, s["take"])
        places.setdefault(s["place"], image_key)
        said = []
        for i, q in enumerate(s["lines"]):
            c = people[q["who"]]
            side = "" if len(shown) < 2 else " on the left" if q["who"] == s["left"] else " on the right"
            tone = f", {q['tone']}" if q["tone"] else ""
            start = f"{c['label']}{side} says" if not i else f"Right after, {c['label']}{side} answers"
            if i and s["lines"][0]["who"] == q["who"]:
                start = f"Then the same character, {c['label']}, adds"
            said.append(f"{start[0].upper()}{start[1:]} in Brazilian Portuguese, with {c['voice']}{tone}: \"{q['text']}\"")
        sounds = f" Ambient sound: {s['sounds'].rstrip('.')}." if s["sounds"] else ""
        video = f"{s['action']} {' '.join(said)}{sounds}{_ACTING}"
        scenes.append(
            {
                "image": {"key": image_key, "prompt": image, "refs": image_refs},
                "clip": {"key": _key("clipe", video, image_key), "prompt": video},
            }
        )
    used = {k for s in scenes for k in s["image"]["refs"]}
    return {"cast": {i: c for i, c in cast.items() if c["key"] in used}, "scenes": scenes}


def seconds(scene: dict) -> float:
    words = sum(len(q["text"].split()) for q in scene["lines"])
    return round(min(7.9, max(3.5, words * 0.38 + 0.8 + 0.5 * (len(scene["lines"]) - 1))), 1)


def warnings(novela: dict, target: int) -> list[str]:
    out = []
    for i, s in enumerate(novela["scenes"]):
        words = sum(len(q["text"].split()) for q in s["lines"])
        if words > MAX_WORDS:
            out.append(f"Cena {i + 1}: {words} palavras não cabem em 8 s; encurte as falas (até {MAX_WORDS}).")
        if len(s.get("context") or "") > MAX_CONTEXT:
            out.append(f"Cena {i + 1}: o texto de contexto está longo para ler a tempo (até {MAX_CONTEXT} letras).")
    if novela["scenes"] and not novela["scenes"][0].get("context"):
        out.append("Cena 1 sem texto de contexto: quem não conhece os personagens pode não entender a briga.")
    total = sum(seconds(s) for s in novela["scenes"])
    if total < target * 0.6:
        out.append(f"O vídeo vai ter cerca de {total:.0f} s, abaixo dos {target} s pedidos.")
    return out
