"""Roteirista e diretor de arte do estilo boneco 3D: a IA cria a história e projeta tudo o que aparece nela.

1. ``write_story``: ideia ou texto da pessoa → história curta, elenco, lugar, objetos e (se couber) um gigante;
2. em paralelo: o mundo, os objetos, o gigante e o visual do elenco, projetados peça por peça;
3. ``storyboard``: divide as falas em planos, com câmera, atuação e som.

O estilo dos bonecos é sempre o mesmo; tema, época, cores, cenário e clima mudam com a história.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from app.core.errors import AppError
from app.media.errors import CancelledError
from app.providers.gemini_client import GeminiError, generate_text
from app.studio_art.brick import acting, creatures, spec
from app.studio_art.brick.parts import PART_MATERIALS, SHAPES

logger = logging.getLogger(__name__)

TIMEOUT = 110.0
RESERVES = ("gemini-3-flash-preview", "gemini-3.6-flash", "gemini-3.8-flash")  # também gratuitos
WORDS_PER_SECOND = 2.85
_S, _N, _B = {"type": "STRING"}, {"type": "NUMBER"}, {"type": "BOOLEAN"}


def _o(required: str, **props: dict) -> dict:
    return {"type": "OBJECT", "properties": props, "required": required.split()}


def _a(item: dict, least: int = 0) -> dict:
    return {"type": "ARRAY", "items": item, **({"description": f"no mínimo {least} itens"} if least else {})}


def _e(options) -> dict:  # noqa: ANN001
    """Vocabulário na descrição: como ``enum``, formatos grandes são recusados pelo Gemini."""
    return {"type": "STRING", "description": "exatamente uma destas palavras: " + ", ".join(options)}


def _list(items) -> str:  # noqa: ANN001
    return (
        "; ".join(f"{k} = {v}" if v else k for k, v in items.items())
        if isinstance(items, dict)
        else ", ".join(items)
    )


_PART = _o(
    "shape material color x y z w h d",
    shape=_e(SHAPES),
    material=_e(PART_MATERIALS),
    **dict.fromkeys(("color", "text"), _S),
    **dict.fromkeys(("x", "y", "z", "w", "h", "d", "rx", "ry", "rz", "n", "ring", "dx", "dy", "dz"), _N),
    mirror=_B,
)
_BONE = _o(
    "shape material color x y z w h d bone",
    **{k: v for k, v in _PART["properties"].items() if k != "text"},
    bone=_e(spec.BONES),
    cover=_B,
)
_WORN = _o(
    "shape material color x y z w h d on", **_PART["properties"], on=_e(("cabeca", "tronco", "costas"))
)
_PERSON = _o(
    "id skin skin_kind shirt fabric pants outfit shoes hair hair_color eyes ears nose tail hat hat_color width",
    **dict.fromkeys(
        (
            "id",
            "skin",
            "shirt",
            "pants",
            "shoes",
            "hair_color",
            "eyes",
            "hat_color",
            "glasses",
            "cape",
            "belt",
            "scarf",
            "gloves",
            "necklace",
            "flower",
            "bow",
        ),
        _S,
    ),
    skin_kind=_e(spec.SKIN_KINDS),
    fabric=_e(spec.FABRICS),
    outfit=_e(spec.OUTFITS),
    hair=_e(spec.HAIRS),
    ears=_e(spec.EARS),
    nose=_e(spec.NOSES),
    tail=_e(spec.TAILS),
    hat=_e(spec.HATS),
    width=_N,
    shorts=_B,
    beard=_B,
    mustache=_B,
    earrings=_B,
    extras=_a(_WORN),
)
_LOOK = _o(
    "sun zenith horizon height side fog clouds stars particles",
    **dict.fromkeys(("sun", "zenith", "horizon"), _S),
    **dict.fromkeys(("height", "side", "fog", "clouds"), _N),
    stars=_B,
    particles=_e(spec.PARTICLES),
)
_SURFACE = _o("material color", material=_e(spec.GROUNDS), color=_S)
STORY = _o(
    "title premise style setting claro escuro mood mood_end narrator_voice narrator_is crowd cast objects giant lines",
    **dict.fromkeys(("title", "premise", "style", "setting", "claro", "escuro", "narrator_is", "crowd"), _S),
    mood=_e(spec.MOODS),
    mood_end=_e(spec.MOODS),
    narrator_voice=_e(spec.VOICES),
    cast=_a(
        _o("id name age voice about", id=_S, name=_S, age=_e(spec.AGES), voice=_e(spec.VOICES), about=_S), 2
    ),
    objects=_a(_o("id name place about", id=_S, name=_S, place=_e(spec.PLACES), about=_S), 7),
    giant=_o("name about place", name=_S, about=_S, place=_e(spec.GIANT_PLACES)),
    lines=_a(_o("who text", who=_S, text=_S), 12),
)
WORLD = _o(
    "ground land relief enclosure backdrop garlands looks",
    ground=_SURFACE,
    land=_SURFACE,
    wall=_o("material color", material=_S, color=_S),
    relief=_e(spec.RELIEFS),
    enclosure=_e(spec.ENCLOSURES),
    garlands=_e(spec.GARLANDS),
    backdrop=_o("kind color", kind=_e(spec.BACKDROPS), color=_S),
    looks=_o("claro escuro", claro=_LOOK, escuro=_LOOK),
)
_PIN = _o("shape material color x y z w h d at", **_PART["properties"], at=_e(creatures.ANCHORS))
GIANT = _o(
    "body material color belly accent dark iris eyes muzzle mouth ears arms tail back cover extras size",
    body=_e(creatures.BODIES),
    material=_e(PART_MATERIALS),
    **dict.fromkeys(("color", "belly", "accent", "dark", "cheeks", "iris"), _S),
    **dict.fromkeys(("eyes", "eye_size", "head_size", "body_width", "size", "turn"), _N),
    slit=_B,
    muzzle=_e(creatures.MUZZLES),
    mouth=_e(creatures.MOUTHS),
    ears=_e(creatures.HEAD_EARS),
    arms=_e(creatures.ARMS),
    tail=_e(creatures.REARS),
    back=_e(creatures.BACKS),
    cover=_o("kind colors", kind=_e(spec.COVERS), colors=_a(_S, 3)),
    extras=_a(_PIN),
    own_parts=_a(_PART),
)
BOARD = _o(
    "lines",
    lines=_a(
        _o(
            "text shots",
            text=_S,
            pause=_N,
            shots=_a(
                _o(
                    "cam look actors crowd giant sound",
                    cam=_e(spec.CAMS),
                    look=_e(("claro", "escuro")),
                    crowd=_e(acting.CROWDS),
                    giant=_e(spec.GIANT_STATES),
                    focus=_S,
                    sound=_e(spec.SOUNDS),
                    shake=_B,
                    actors=_a(
                        _o(
                            "who do feel",
                            who=_S,
                            do=_e(acting.ACTIONS),
                            feel=_e(acting.FEELS),
                            prop=_S,
                            faces=_e(("camera", "outro", "lado", "fundo")),
                        )
                    ),
                ),
                1,
            ),
        ),
        12,
    ),
)


def _objects(n: int) -> dict:
    item = _o(
        "id count palette parts",
        id=_S,
        count=_N,
        palette=_a(_S),
        moves=_e(("parado", "flutua", "gira", "balanca")),
        parts=_a(_PART, 6),
    )
    return _o("objects", objects=_a(item, n))


def _cast(n: int) -> dict:
    return _o("cast crowd", cast=_a(_PERSON, n), crowd=_a(_PERSON, 4))


def ask(
    prompt: str,
    schema: dict,
    temperature: float,
    transport: httpx.BaseTransport | None = None,
    *,
    think: bool = False,
    enough: Callable[[dict], bool] = bool,
) -> dict:
    """Pergunta em JSON. Sobrecarga ou JSON quebrado: espera um pouco e tenta de novo."""
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "maxOutputTokens": 60000,
        },
    }
    if not think:  # projetar peças é longo, não difícil: pensar pouco evita estourar o tempo
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "low"}
    for attempt in range(3):
        try:
            text, model = generate_text(body, transport, TIMEOUT, RESERVES)
            data = json.loads(text)
            if isinstance(data, dict) and enough(data):
                logger.warning("Boneco 3D: resposta de %s (%s letras)", model, len(text))
                return data
            raise ValueError("resposta fora do formato ou incompleta")
        except GeminiError as exc:
            if exc.kind == "auth" or attempt == 2:
                raise
        except ValueError as exc:
            if attempt == 2:
                raise GeminiError("bad_response", "JSON inválido") from exc
        if transport is None:
            time.sleep(8 * (attempt + 1))
    raise GeminiError("unavailable")


def _rows(data: dict, key: str) -> list[dict]:
    return [q for q in data.get(key) or [] if isinstance(q, dict)]


# ------------------------------------------------------------------------------- história
def write_story(
    idea: str,
    *,
    seconds: int = 45,
    avoid: list[str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    words = round(seconds * WORDS_PER_SECOND)
    skip = f" NÃO repita estes temas: {'; '.join(avoid)}." if avoid else ""
    prompt = f"""Você é o melhor roteirista de vídeos curtos virais do Brasil (TikTok/Reels), de animação 3D com bonecos de brinquedo.
PEDIDO DA PESSOA: {idea.strip()[:6000]}

Se o pedido já for uma história, mantenha os fatos e os nomes dela e melhore ritmo, humor e final. Se for só um tema, invente a história.
COMO É UM ROTEIRO QUE PRENDE:
- A 1ª frase (até 12 palavras) já joga uma situação ABSURDA e visual, dita como a coisa mais normal do mundo. Nada de "era uma vez", de saudação ou de pergunta ao público.
- Quem narra está dentro da história, em 1ª pessoa, com voz de gente de verdade: português brasileiro falado, "a gente", "pra", "tá". Frases de 4 a 12 palavras.
- Regras estranhas do lugar, com detalhes específicos e engraçados (números exatos, comida, burocracia, parente, vizinho). Uma piada curta a cada 2 ou 3 frases, seca, sem explicar.
- Personagens falam: 3 a 5 falas curtinhas deles (até 7 palavras), que mostram personalidade.
- No meio algo quebra a regra e a tensão sobe. Perto do fim, uma VIRADA que muda o sentido do começo (era o contrário do que se pensava). Última frase: um gancho aberto de arrepiar ou de rir.
- Tudo o que é dito dá para VER. Nada de abstração, moral da história, palavrão, marca, pessoa real, sangue ou medo pesado: é para toda a família.
- Coerência: a virada precisa ter sido plantada antes. Releia e corte o que não serve.
TAMANHO: {words - 12} a {words + 14} palavras faladas no total, em 14 a 22 falas (lines). Uma frase por fala.{skip}

CAMPOS:
title = título curto. premise = a história em 2 frases, com a virada. style = o estilo visual desta história (época, cores, clima, arquitetura), bem diferente do comum.
narrator_voice: {_list(spec.VOICES)}. narrator_is = id do personagem que narra. mood e mood_end (trilha do começo e do fim): {_list(spec.MOODS)}.
cast = 2 a 4 personagens: id (sem acento), name, age ({_list(spec.AGES)}), voice (diferente do narrador para os outros), about = aparência marcante, do tema (roupa, chapéu, acessórios, se é bicho, robô, ET...).
crowd = como são os figurantes (o povo do lugar), do tema.
setting = o lugar principal, um só, descrito com o chão, as construções, o fundo e o que há no céu. claro = como é a luz nas cenas claras. escuro = nas cenas escuras (noite, eclipse, tempestade).
objects = 7 a 9 objetos a projetar: id, name, about (forma, cores, detalhes) e place, UM de: {_list(spec.PLACES)}. Obrigatório: 1 marco, 2 ou 3 de lados (construções diferentes), 1 ou 2 de praca, 1 de espalhado, 1 ou 2 de mao ou palco que importem na história.
giant = o elemento COLOSSAL da história (bicho, objeto vivo, criatura, com olhos expressivos), do tamanho de uma montanha: name, about (forma do corpo e da cabeça, cores, cobertura), place ({_list(spec.GIANT_PLACES)}). É o que faz parar de rolar a tela; ele precisa importar na virada.
lines = who ("narrador", o id de um personagem ou "gigante") e text. O narrador fala como "narrador"."""
    data = ask(prompt, STORY, 1.05, transport, think=True, enough=lambda d: len(_rows(d, "lines")) >= 2)
    if not data.get("lines"):
        raise GeminiError("bad_response", "roteiro vazio")
    return data


def _brief(story: dict) -> str:
    lines = "\n".join(f"{i + 1}. {q.get('who')}: {q.get('text')}" for i, q in enumerate(story["lines"]))
    return f"""HISTÓRIA "{story.get("title")}": {story.get("premise")}
ESTILO VISUAL: {story.get("style")}
LUGAR: {story.get("setting")}
LUZ CLARA: {story.get("claro")} | LUZ ESCURA: {story.get("escuro")}
FALAS:
{lines}{story.get("wish") or ""}"""


_GUIDE = f"""COMO DESCREVER PEÇAS (parts). Eixos: x para a direita, y para cima, z para a FRENTE (lado da câmera). x e z = CENTRO da peça; y = altura da BASE da peça (em cima de outra = topo da outra). w, h, d = largura, altura, profundidade. rx, ry, rz = giros em graus em torno do centro da peça.
shape: {_list(SHAPES)}.
material: {_list(PART_MATERIALS)}. (luz = emite luz; brilho = verniz; pelo, escama, pena, gelo, lava, tijolo, reboco, madeira, pedra têm textura própria)
Repetição: n cópias com deslocamento dx, dy, dz; ou n cópias em roda, com ring = raio (a roda fica em volta de x, z). mirror = true cria a cópia espelhada em x (use para pares).
color = #RRGGBB. Use cores vivas e variadas, com 3 a 5 tons que combinem, nunca tudo da mesma cor."""

_OBJECT_EXAMPLE = '{"id":"barraca_pastel","count":4,"palette":["#e2574c","#2f9c8f","#f0a03c"],"moves":"parado","parts":[{"shape":"caixa","material":"madeira","color":"#e2574c","x":0,"y":0,"z":0,"w":3.2,"h":1.1,"d":1.6},{"shape":"caixa","material":"madeira","color":"#f3e3c3","x":0,"y":1.1,"z":0.1,"w":3.5,"h":0.12,"d":2},{"shape":"cilindro","material":"madeira","color":"#7a4a2a","x":1.5,"y":0,"z":0.7,"w":0.14,"h":3,"d":0.14,"mirror":true},{"shape":"cilindro","material":"madeira","color":"#7a4a2a","x":1.5,"y":0,"z":-0.7,"w":0.14,"h":3.3,"d":0.14,"mirror":true},{"shape":"toldo","material":"tecido","color":"#d8413a","x":0,"y":2.9,"z":0.4,"w":3.7,"h":0.5,"d":2.4},{"shape":"placa","material":"madeira","color":"#ffd24a","text":"PASTEL","x":0,"y":3.3,"z":0.9,"w":2.2,"h":0.8,"d":0.1},{"shape":"capsula","material":"brilho","color":"#e8a23a","x":-1.1,"y":1.22,"z":0.3,"w":0.4,"h":0.16,"d":0.26,"n":5,"dx":0.5},{"shape":"esfera","material":"luz","color":"#ffd27a","x":-1.3,"y":2.6,"z":0.9,"w":0.2,"h":0.24,"d":0.2,"n":4,"dx":0.87}]}'


def design_world(story: dict, transport: httpx.BaseTransport | None = None) -> dict:
    prompt = f"""Você é diretor de arte de animação 3D. Defina o terreno, o fundo e a luz do lugar desta história.
{_brief(story)}

ground = chão da área central (material e color); land = terreno em volta. Materiais: {_list(spec.GROUNDS)}.
relief: {_list(spec.RELIEFS)}. (com "ilha", land é o que há lá embaixo: agua, lava, ou neve branca para parecer nuvem)
enclosure: aberto, caverna ou sala. Use "aberto" sempre que der (o gigante precisa de céu); wall = material e cor das paredes, se for caverna ou sala.
backdrop = o que há no horizonte: kind {_list(spec.BACKDROPS)}; color.
garlands = o que cruza por cima da área central: {_list(spec.GARLANDS)}.
looks.claro e looks.escuro: sun (cor da luz principal), zenith (cor do alto do céu), horizon (cor do horizonte e da névoa), height (altura do sol em graus: 15 a 70), side (-70 a 70: de que lado vem a luz), fog (0 a 1; comum 0.2, debaixo d'água 0.8), clouds (0 a 1), stars, particles ({_list(spec.PARTICLES)}).
TODAS as cores (chão, terreno, fundo, sol, céu) são códigos #RRGGBB, nunca nomes. As cores do céu são o que mais muda o estilo: fuja do azul comum quando a história pedir (céu rosa, verde-água, laranja de deserto, roxo de magia). claro precisa ser BEM iluminado; escuro, colorido e não preto."""
    return ask(prompt, WORLD, 0.8, transport)


def design_objects(
    story: dict, items: list[dict], transport: httpx.BaseTransport | None = None
) -> list[dict]:
    briefs = "\n".join(
        f"- id {o.get('id')} | place {o.get('place')} | {o.get('name')}: {o.get('about')}" for o in items
    )
    prompt = f"""Você é modelador 3D de uma animação com bonecos de brinquedo. Projete estes objetos, peça por peça, no estilo da história.
{_brief(story)}

OBJETOS A PROJETAR (todos, com o mesmo id):
{briefs}

{_GUIDE}
ESCALA em metros: um adulto tem 2.0 de altura e uma criança 1.45. Porta 1.1 x 2.2; mesa 0.9 de altura; casa de lados 5 a 7 de largura, 4 a 8 de altura e 5 de profundidade; marco 9 a 15 de largura e 9 a 16 de altura; praca 1 a 4; palco 0.8 a 3; mao 0.3 a 0.7; espalhado 3 a 9; ceu 2 a 6.
FACHADA: a frente do objeto é +z. Portas, janelas e placas ficam na frente, com z = metade da profundidade da parede e d de 0.12 a 0.2.
CAPRICHO: 12 a 34 peças por objeto (mao: 5 a 12). Primeiro o volume principal, depois base, molduras, telhado ou topo, e por fim os detalhes que contam a história (letreiro com piada curta, canos, vasos, luzes, enfeites). As peças precisam se ENCOSTAR: nada flutuando. O objeto tem de ser reconhecido só pela silhueta.
Cada objeto diferente dos outros na forma, não só na cor. count = quantas cópias (praca 2 a 6, espalhado 60 a 200, ceu 3 a 10, outros 1). palette = 3 a 5 cores para variar a cor principal entre as cópias de lados, praca e espalhado (vazio nos outros). moves (só para ceu): flutua, gira ou balanca.
EXEMPLO do nível de detalhe esperado: {_OBJECT_EXAMPLE}"""
    made = {
        spec.slug(o.get("id")): o
        for o in ask(
            prompt,
            _objects(len(items)),
            0.7,
            transport,
            enough=lambda d: len(_rows(d, "objects")) >= len(items),
        ).get("objects")
        or []
        if isinstance(o, dict)
    }
    out = []
    for i, o in enumerate(items):
        got = made.get(spec.slug(o.get("id"))) or (
            list(made.values())[i] if len(made) == len(items) else None
        )
        if got:
            out.append({**got, "id": o.get("id"), "name": o.get("name"), "place": o.get("place")})
    return out


def design_giant(story: dict, transport: httpx.BaseTransport | None = None) -> dict | None:
    g = story.get("giant") or {}
    if not g.get("name"):
        return None
    prompt = f"""Você é escultor de criaturas de uma animação 3D fofa e impressionante. Escolha o visual do GIGANTE desta história.
{_brief(story)}

GIGANTE: {g.get("name")} — {g.get("about")}

O corpo já vem bem proporcionado; você escolhe as partes que o deixam reconhecível e único:
body: {_list(creatures.BODIES)}.
muzzle: {_list(creatures.MUZZLES)}. mouth: {_list(creatures.MOUTHS)}. ears: {_list(creatures.HEAD_EARS)}. arms: {_list(creatures.ARMS)}. tail: {_list(creatures.REARS)}. back (nas costas): {_list(creatures.BACKS)}.
material da pele: {_list(PART_MATERIALS)}.
cover = cobertura de milhares de pecinhas em relevo: {_list(spec.COVERS)}; colors = 3 a 5 cores, de cima para baixo, próximas de color.
color (corpo), belly (barriga e focinho, bem mais clara), accent (chifres, bico, parte de dentro da orelha: contrastante), dark (nariz e unhas), cheeks (bochechas; vazio = sem), iris: sempre #RRGGBB, vivas e do tema.
eyes 1 a 3; eye_size 0.75 a 1.4; head_size 0.85 a 1.25; body_width 0.8 a 1.25; slit = pupila de gato ou réptil; size = altura em metros (32 a 60); turn = giro (-25 a 25).
extras = 3 a 12 peças que contam a história (chapéu, coroa, óculos, antena, casinhas nas costas, bandeira, cachecol...), cada uma presa em at: {_list(creatures.ANCHORS)}. x, y, z são relativos a esse ponto (y para cima, z para a frente). O gigante tem 10 de altura e a cabeça tem 5 de largura: um chapéu tem uns 4 de largura. NÃO cubra os olhos.
own_parts = só para body objeto: 5 a 20 peças do objeto inteiro (de y = 0 a y = 10), com o volume principal grande e liso na frente, onde vai o rosto. Vazio nos outros casos.

{_GUIDE}"""
    data = ask(prompt, GIANT, 0.8, transport, enough=lambda d: spec.clean_giant(d) is not None)
    return {**data, "name": g.get("name"), "place": g.get("place")}


def design_cast(story: dict, transport: httpx.BaseTransport | None = None) -> dict:
    n = len(story.get("cast") or [1])
    people = "\n".join(
        f"- id {c.get('id')} | {c.get('name')}, {c.get('age')}: {c.get('about')}"
        for c in story.get("cast") or []
    )
    prompt = f"""Você é figurinista de uma animação 3D com bonecos de brinquedo (corpo de blocos arredondados, cabeça grande e olhos expressivos). O corpo é sempre o mesmo; você define a aparência.
{_brief(story)}

PERSONAGENS (cast, com o mesmo id):
{people}
FIGURANTES (crowd, 4 a 5 tipos diferentes entre si, ids f1, f2...): {story.get("crowd")}

skin = cor da pele, do pelo ou da lataria; skin_kind: {_list(spec.SKIN_KINDS)}. Gente: skin_kind pele, com tons de pele brasileiros variados.
shirt, pants, shoes, hair_color, eyes, hat_color = cores vivas que contrastem entre os personagens. fabric (estampa da blusa): {_list(spec.FABRICS)}. outfit: {_list(spec.OUTFITS)} (traje = espacial ou de mergulho; jaleco = aberto na frente).
hair: {_list(spec.HAIRS)} (coques = dois coques). hat: {_list(spec.HATS)}. ears: {_list(spec.EARS)}. nose: {_list(spec.NOSES)}. tail: {_list(spec.TAILS)}. Bichos, robôs e ETs: hair nenhum e ears e nose próprios.
Opcionais, só se combinarem (#RRGGBB liga; vazio desliga): glasses, cape, belt, scarf, gloves, necklace, flower, bow. width 0.85 (magro) a 1.35 (largo). shorts, beard, mustache, earrings.
extras = 3 a 12 peças que fazem CADA personagem do cast ser único e do tema (tapa-olho, estrela de xerife, mochila, óculos de solda, coroa de algas, pena no chapéu...). Nos figurantes, 0 a 4 peças.
{_GUIDE}
Nos extras: on = cabeca, tronco ou costas, e medidas bem pequenas.
- cabeca: caixa de 0.66 de largura (x de -0.33 a 0.33), 0.58 de altura (y de 0 no queixo a 0.58 no topo) e 0.56 de profundidade (rosto em z = 0.28). Olhos em x = ±0.145, y = 0.325 (NÃO os cubra). Topo: y = 0.58. Peças de 0.05 a 0.4.
- tronco: 0.62 de largura, y de 0 (cintura) a 0.6 (ombros), frente em z = 0.2. - costas: igual, com z positivo para trás.
As peças encostam no corpo."""
    return ask(
        prompt,
        _cast(n),
        0.8,
        transport,
        enough=lambda d: len(_rows(d, "cast")) >= n and len(_rows(d, "crowd")) >= 2,
    )


def storyboard(story: dict, transport: httpx.BaseTransport | None = None) -> list[dict]:
    ids = ", ".join(str(c.get("id")) for c in story.get("cast") or [])
    objects = "; ".join(f"{o.get('id')} ({o.get('place')})" for o in story.get("objects") or [])
    giant = (story.get("giant") or {}).get("name") or "não há"
    prompt = f"""Você é diretor de animação de vídeos curtos virais. Transforme as falas em planos de câmera.
{_brief(story)}
PERSONAGENS: {ids}. Quem narra é {story.get("narrator_is")}. OBJETOS: {objects}. GIGANTE: {giant}.

Devolva TODAS as falas, na ordem, com o mesmo who e o mesmo texto. Em text, ponha | onde a câmera corta: frases com 6 palavras ou mais têm 1 corte (às vezes 2); as curtas, nenhum. shots tem um plano para cada trecho. Alvo: um corte a cada 1,2 a 1,8 segundo (4 ou 5 palavras).
cam: {_list(spec.CAMS)}.
look: claro ou escuro. Mude de claro para escuro (ou o contrário) quando a história vira; não fique trocando.
actors = quem aparece (0 a 3), o primeiro é o principal: who; do: {_list(acting.ACTIONS)}; feel: {_list(acting.FEELS)}; prop = id de um objeto de place mao, se segura algo (com segura, mostra, oferece, come, martela, cava ou sopra); faces: camera, outro (um para o outro), lado ou fundo.
crowd = o que o povo faz ao fundo: {_list(acting.CROWDS)}.
giant = estado do gigante no plano: {_list(spec.GIANT_STATES)}. Mantenha a continuidade: se dorme, dorme em todos os planos até acordar.
focus = id do objeto, quando cam = objeto (objetos de lados, praca, palco ou marco). sound: {_list(spec.SOUNDS)} (só em 1 de cada 3 planos). shake = tremor da câmera em momentos de impacto.
pause = silêncio em segundos DEPOIS da fala (0 quase sempre; 0.5 a 1 antes da virada).
REGRAS: 1º plano mostra o gigante ou o absurdo da 1ª frase (geral, gigante ou costas). O que se diz é o que se vê: cada plano ilustra as palavras daquele trecho. Quem fala aparece falando (close ou medio, do = fala, grita ou cochicha). Nunca repita a mesma cam duas vezes seguidas; varie entre aberto e fechado. Use gigante_rosto, gigante_olho, costas e vista_gigante nos momentos fortes. Último plano: o mais impactante, com o gigante ou um close, e pause 0.6."""
    return (
        ask(
            prompt,
            BOARD,
            0.6,
            transport,
            enough=lambda d: len(_rows(d, "lines")) >= 0.8 * len(story["lines"]),
        ).get("lines")
        or []
    )


# ------------------------------------------------------------------------------- tudo junto
SWAP = {
    "geral": "corpo", "aereo": "costas", "corpo": "medio", "medio": "close", "close": "corpo", "pes": "corpo", "costas": "heroi", "heroi": "medio",
    "multidao": "geral", "marco": "geral", "objeto": "medio", "gigante": "costas", "gigante_rosto": "gigante", "gigante_olho": "gigante_rosto", "vista_gigante": "gigante_olho",
}  # fmt: skip


def _vary(lines: list[dict]) -> list[dict]:
    """Dois planos seguidos nunca têm a mesma câmera (objetos diferentes podem)."""
    last = ("", "")
    for line in lines:
        for s in line["shots"]:
            now = (spec.pick(s.get("cam"), spec.CAMS, "medio"), str(s.get("focus") or ""))
            if now[0] == last[0] and (now[0] != "objeto" or now == last):
                now = (SWAP[now[0]], "")
                s["cam"] = now[0]
            last = now
    end = lines[-1]["shots"][-1] if lines else {}
    if end.get("cam") in ("vista_gigante", "aereo", "multidao"):  # termina de perto, com impacto
        before = lines[-1]["shots"][-2:-1]
        end["cam"] = "gigante_rosto" if not before or before[0].get("cam") != "gigante_rosto" else "gigante"
    return lines


def _same_words(story: list[dict], board: list[dict]) -> list[dict]:
    """O texto falado é sempre o da história; do diretor vêm só os cortes e os planos."""

    def fold(text: object) -> str:
        return "".join(ch for ch in str(text).lower() if ch.isalnum())

    out = []
    for i, q in enumerate(story):
        said = " ".join(str(q.get("text") or "").replace("|", " ").split())
        same = [b for b in board[max(0, i - 2) : i + 3] if fold(b.get("text")) == fold(said)]
        b = same[0] if same else (board[i] if i < len(board) else {})
        shots = b.get("shots") or [{"cam": "medio" if i % 2 else "geral", "look": "claro"}]
        text = b["text"] if same else said
        if not same and len(shots) > 1:  # sem os cortes certos: divide por igual
            w = said.split()
            n = min(len(shots), max(1, len(w) // 3))
            text = " | ".join(" ".join(w[k * len(w) // n : (k + 1) * len(w) // n]) for k in range(n))
        shots = [dict(shots[min(k, len(shots) - 1)]) for k in range(text.count("|") + 1)]
        out.append({"who": q.get("who"), "text": text, "shots": shots, "pause": b.get("pause") or 0})
    return out


def _dress(people: list[dict], looks: dict, seed: int) -> list[dict]:
    """Junta história e figurino; quem ficou sem figurino ganha cores próprias, nunca as de outro."""
    by = {spec.slug(c.get("id")): c for c in looks.get("cast") or [] if isinstance(c, dict)}
    skins, shirts = ("#8a5530", "#d9a878", "#5f3a22", "#efc49a"), ("#e2574c", "#4fa88b", "#f0a03c", "#7f56b0")
    out = []
    for i, c in enumerate(people):
        k = (seed + i) % 4
        old = c.get("age") == "idoso"
        plain = {
            "skin": skins[k],
            "shirt": shirts[k],
            "hair": ("curto", "coque", "cachos", "liso")[k],
            "hair_color": "#d5d0ca" if old else "#2a1810",
        }
        out.append(
            {
                **plain,
                **by.get(spec.slug(c.get("id")), {}),
                **{q: c.get(q) for q in ("id", "name", "age", "voice")},
            }
        )
    return out


def compose(
    idea: str,
    *,
    seconds: int = 45,
    avoid: list[str] | None = None,
    transport: httpx.BaseTransport | None = None,
    store: Path | None = None,
    on_progress: Callable[[float, str], None] = lambda _p, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> dict:
    """Ideia → ``{"script": roteiro conferido, "raw": criação da IA, "story": história, "notes": avisos}``.

    Com ``store``, cada parte pronta fica em disco: se a IA gratuita cair no meio, a próxima tentativa
    só pede o que faltou.
    """
    notes: list[str] = []
    done, total = [0], [1]

    def part(label: str, name: str, job, *args):  # noqa: ANN001, ANN002, ANN202
        if is_cancelled():
            raise CancelledError
        data = make(label, name, job, *args)
        done[0] += 1
        if total[0] > 1:
            on_progress(30 + 65 * done[0] / total[0], f"Pronto: {label} ({done[0]} de {total[0]})")
        return data

    def make(label: str, name: str, job, *args):  # noqa: ANN001, ANN002, ANN202
        path = store / f"{name}.json" if store else None
        if path and path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        try:
            data = job(*args, transport)
        except GeminiError as exc:
            logger.warning("Boneco 3D: %s falhou (%s %s)", name, exc.kind, exc.detail)
            notes.append(f"A IA não conseguiu criar {label}; usei uma versão simples.")
            return None
        if path:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    if store:
        store.mkdir(parents=True, exist_ok=True)
    on_progress(5, "Escrevendo a história")
    story = part(
        "a história", "historia", lambda t: write_story(idea, seconds=seconds, avoid=avoid, transport=t)
    )
    if story is None:
        raise AppError(
            "ai_unavailable",
            "A IA gratuita está sobrecarregada ou sem cota agora. Tente de novo em alguns minutos.",
            503,
        )
    items = [o for o in story.get("objects") or [] if isinstance(o, dict) and o.get("id")][:10]
    groups = [items[i : i + 2] for i in range(0, len(items), 2)]
    done[0], total[0] = 0, 4 + len(groups)
    on_progress(30, "Criando o mundo, os personagens e o gigante")
    with ThreadPoolExecutor(2) as pool:
        board = pool.submit(part, "os planos", "planos", storyboard, story)
        world = pool.submit(part, "o terreno", "mundo", design_world, story)
        giant = pool.submit(part, "o gigante", "gigante", design_giant, story)
        cast = pool.submit(part, "o figurino", "elenco", design_cast, story)
        made = [
            pool.submit(part, "alguns objetos", f"objetos_{i}", design_objects, story, g)
            for i, g in enumerate(groups)
        ]
    looks, seed = cast.result() or {}, sum(map(ord, str(story.get("title")))) % 997 + 1
    raw = {
        **{
            k: story.get(k)
            for k in ("title", "premise", "style", "mood", "mood_end", "narrator_voice", "narrator_is")
        },
        "world": world.result() or {},
        "objects": [o for m in made for o in (m.result() or [])],
        "giant": giant.result(),
        "cast": _dress(story.get("cast") or [], looks, seed),
        "crowd": {"types": looks.get("crowd") or []},
        "lines": _vary(_same_words(story["lines"], board.result() or [])),
        "seed": seed,
    }
    return {"script": spec.clean(raw), "raw": raw, "story": story, "notes": list(dict.fromkeys(notes))}


def plain_lines(script: dict) -> list[dict]:
    """Falas conferidas de volta ao formato de entrada (texto com ``|`` nos cortes)."""
    return [
        {"who": q["who"], "text": " | ".join(q["parts"]), "shots": q["shots"], "pause": q["pause"]}
        for q in script["lines"]
    ]


def redo(
    raw: dict, story: dict, part: str, wish: str = "", *, transport: httpx.BaseTransport | None = None
) -> dict:
    """Outra versão de uma parte da criação; o resto (e as falas editadas) fica como está."""
    said = [{"who": q["who"], "text": q["text"].replace(" |", "")} for q in plain_lines(spec.clean(raw))]
    ask_for = wish.strip()[:300] or "faça uma versão bem diferente da anterior, ainda fiel à história"
    story = {
        **story,
        "lines": said,
        "wish": f"\nPEDIDO DA PESSOA PARA ESTA NOVA VERSÃO (vale mais que as descrições): {ask_for}",
    }
    out = dict(raw)
    if part == "mundo":
        out["world"] = design_world(story, transport)
    elif part == "gigante":
        giant = design_giant(story, transport)
        if giant:
            out["giant"] = giant
    elif part == "elenco":
        looks = design_cast(story, transport)
        voices = {spec.slug(c.get("id")): c.get("voice") for c in raw.get("cast") or []}
        people = [
            {**c, "voice": voices.get(spec.slug(c.get("id"))) or c.get("voice")}
            for c in story.get("cast") or []
        ]
        out["cast"] = _dress(people, looks, int(raw.get("seed") or 1))
        out["crowd"] = {"types": looks.get("crowd") or []}
    elif part == "planos":
        out["lines"] = _vary(_same_words(said, storyboard(story, transport)))
    elif part == "objetos":
        items = [o for o in story.get("objects") or [] if isinstance(o, dict) and o.get("id")][:10]
        groups = [items[i : i + 2] for i in range(0, len(items), 2)]

        def draw(group: list[dict]) -> list[dict] | GeminiError:
            try:
                return design_objects(story, group, transport)
            except GeminiError as exc:
                return exc

        with ThreadPoolExecutor(2) as pool:
            made = list(pool.map(draw, groups))
        bad = [m for m in made if isinstance(m, GeminiError)]
        if made and len(bad) == len(made):
            raise bad[0]
        new = {o["id"]: o for m in made if not isinstance(m, GeminiError) for o in m}
        old = {o.get("id"): o for o in raw.get("objects") or []}
        out["objects"] = [new.get(k) or old[k] for k in dict.fromkeys([*old, *new])]
    spec.clean(out)
    return out
