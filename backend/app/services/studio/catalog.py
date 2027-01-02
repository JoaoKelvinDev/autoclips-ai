"""Catálogo do Studio: objetivos, tons, estilos, personagens/objetos (com palavras-chave em pt) e
marcadores de assunto sensível.

Os desenhos (SVG próprios, estilo cartoon 2D chapado com contorno escuro) entram na Fase 0.7B;
aqui ficam as chaves usadas pelo storyboard para escolher o que aparece em cada cena.
"""

from __future__ import annotations

OBJECTIVES = {
    "explain": "Explicar",
    "summarize": "Resumir",
    "context": "Contextualizar",
    "story": "Contar uma história",
    "curiosity": "Curiosidade",
}

TONES = {"informativo": "Informativo", "descontraido": "Descontraído", "documental": "Documental"}

# Só fica "available" o estilo que tiver renderizador (spec §24.2: não mostrar estilo sem renderizador).
DIORAMA_STYLE = "maquete_3d"
BRICK_STYLE = "boneco_3d"
FRUIT_STYLE = "frutas_reais"
STYLES = {
    "cartoon_2d": {"label": "Cartoon 2D (personagens e objetos chapados)", "available": True},
    BRICK_STYLE: {"label": "Boneco 3D (história e mundo criados pela IA)", "available": True},
    FRUIT_STYLE: {"label": "Frutas realistas (novelinha gerada no Google Flow)", "available": True},
    DIORAMA_STYLE: {"label": "Maquete 3D (história narrada em cenário low-poly)", "available": True},
    "motion_graphics": {"label": "Motion graphics (formas, números, ícones)", "available": True},
    "whiteboard": {"label": "Quadro branco", "available": False},
    "paper_cut": {"label": "Recorte / paper cut", "available": False},
    "infographic": {"label": "Infográfico animado", "available": False},
    "stylized_3d": {"label": "3D estilizado (exige provedor pago)", "available": False},
}

DURATIONS = (30, 45, 60, 90, 120)
WORDS_PER_SECOND = 2.6  # ritmo médio de narração em pt-BR

CHARACTERS = {
    "presenter": {"label": "Apresentador(a)", "keywords": ()},
    "worried": {
        "label": "Pessoa preocupada",
        "keywords": (
            "golpe",
            "risco",
            "alerta",
            "perigo",
            "cuidado",
            "problema",
            "crise",
            "queda",
            "perda",
            "denuncia",
            "investigacao",
            "prejuizo",
            "falha",
            "erro",
            "vazamento",
            "ataque",
        ),
    },
    "happy": {
        "label": "Pessoa feliz",
        "keywords": (
            "sucesso",
            "vitoria",
            "ganho",
            "melhora",
            "aprovado",
            "conquista",
            "recorde",
            "alta",
            "beneficio",
            "gratis",
            "resolve",
            "funcionou",
            "queda de casos",
            "protegido",
        ),
    },
    "hacker": {
        "label": "Hacker",
        "keywords": ("hacker", "criminoso", "invadid", "senha", "phishing", "golpista"),
    },
    "thinking": {
        "label": "Pessoa pensando",
        "keywords": ("por que", "como", "sera", "duvida", "entenda", "?"),
    },
    # Fase 0.7C
    "elder": {
        "label": "Idoso(a)",
        "keywords": (
            "idoso",
            "aposentad",
            "inss",
            "terceira idade",
            " avo ",
            " avos ",
            "velhice",
            "previdencia",
        ),
    },
    "student": {
        "label": "Estudante",
        "keywords": (
            "aluno",
            "estudante",
            "enem",
            "escola",
            "vestibular",
            "faculdade",
            "prova",
            "universitari",
        ),
    },
    "doctor": {
        "label": "Médico(a)",
        "keywords": ("medic", "hospital", "doenca", "vacina", "paciente", "tratamento", "dengue", "sus "),
    },
    "worker": {
        "label": "Trabalhador(a)",
        "keywords": (
            "trabalhador",
            "emprego",
            "desemprego",
            "salario minimo",
            "clt",
            "obra",
            "fabrica",
            "greve",
        ),
    },
    "business": {
        "label": "Empresário(a)",
        "keywords": (
            "empresa",
            "empresari",
            "mercado financeiro",
            "bolsa",
            "investiment",
            "negocio",
            "lucro",
            "startup",
        ),
    },
    # Fase 0.7F (modo história): protagonistas comuns.
    "woman": {"label": "Mulher (casual)", "keywords": ("esposa", "namorada", "mulher", "mae ")},
    "man": {"label": "Homem (casual)", "keywords": ("marido", "namorado", "homem", "pai ")},
    # Fase 0.7E (cidade): personagens de hoje, valem fora dos mundos também.
    "police": {
        "label": "Policial",
        "keywords": ("policial", "policia", "delegad", "guarda", "viatura", "patrulha", "seguranca publica"),
    },
    "nurse": {
        "label": "Enfermeira(o)",
        "keywords": ("enfermeir", "enfermagem", "posto de saude", " ubs", "plantao", "atendimento"),
    },
    "courier": {
        "label": "Entregador(a)",
        "keywords": ("entregador", "entrega", "delivery", "ifood", "motoboy", "encomenda", "correios"),
    },
    # Fase 0.7D: figurinos da Idade Média (só entram quando o mundo do projeto é "medieval").
    "knight": {
        "label": "Cavaleiro",
        "world": "medieval",
        "keywords": (
            "cavaleiro",
            "guerreiro",
            "soldado",
            "batalha",
            "guerra",
            "armadura",
            "exercito",
            "cruzada",
        ),
    },
    "king": {
        "label": "Rei",
        "world": "medieval",
        "keywords": (
            " rei ",
            " rei,",
            " rei.",
            "monarca",
            "reinado",
            "trono",
            "coroado",
            "imperador",
            "soberano",
        ),
    },
    "queen": {
        "label": "Rainha",
        "world": "medieval",
        "keywords": ("rainha", "princesa", "imperatriz", "dama", "nobreza"),
    },
    "peasant": {
        "label": "Camponês(a)",
        "world": "medieval",
        "keywords": (
            "campones",
            "servo",
            "servos",
            "plebe",
            "aldeao",
            "colheita",
            "fome",
            "povo",
            "agricult",
        ),
    },
    "monk": {
        "label": "Monge",
        "world": "medieval",
        "keywords": ("monge", "igreja", "mosteiro", "abadia", "padre", "bispo", "papa", " fe ", "manuscrito"),
    },
    "wizard": {
        "label": "Mago",
        "world": "medieval",
        "keywords": ("mago", "magia", "feitic", "bruxa", "alquimi", "lenda", "misterio", "profecia", "pocao"),
    },
}

PROPS = {
    "padlock": {
        "label": "Cadeado",
        "keywords": ("senha", "seguranca", "bloquead", "protecao", "privacidade"),
    },
    "shield": {
        "label": "Escudo",
        "keywords": ("proteg", "verificacao", "defesa", "antivirus", "duas etapas"),
    },
    "phone": {
        "label": "Celular",
        "keywords": ("celular", "whatsapp", "mensagem", "aplicativo", "app", "sms", "pix"),
    },
    "laptop": {
        "label": "Computador",
        "keywords": ("computador", "internet", "site", "online", "inteligencia artificial", " ia ", "dados"),
    },
    "coin": {
        "label": "Moedas",
        "keywords": ("dinheiro", "real", "reais", "preco", "custo", "salario", "pagamento"),
    },
    "bank": {
        "label": "Banco",
        "keywords": ("banco", "juros", "credito", "emprestimo", "financeiro", "selic", "banco central"),
    },
    "chart_up": {
        "label": "Gráfico subindo",
        "keywords": ("aumento", "alta", "cresce", "subiu", "recorde", "inflacao"),
    },
    "chart_down": {"label": "Gráfico caindo", "keywords": ("queda", "caiu", "diminui", "reducao", "recuo")},
    "newspaper": {"label": "Jornal", "keywords": ("noticia", "jornal", "anuncia", "divulga", "publicou")},
    "megaphone": {
        "label": "Megafone",
        "keywords": ("anuncio", "campanha", "aviso", "comunicado", "greve", "protesto", "manifestacao"),
    },
    "warning": {"label": "Alerta", "keywords": ("alerta", "atencao", "perigo", "risco", "cuidado", "golpe")},
    "check": {"label": "Certo", "keywords": ("confirmado", "aprovado", "resolvido", "funciona", "dica")},
    "lightbulb": {"label": "Lâmpada (ideia)", "keywords": ("ideia", "dica", "entenda", "explica", "solucao")},
    "globe": {
        "label": "Globo",
        "keywords": ("mundo", "internacional", "pais", "paises", "global", "eua", "china"),
    },
    "house": {"label": "Casa", "keywords": ("casa", "moradia", "aluguel", "imovel", "familia")},
    "car": {"label": "Carro", "keywords": ("carro", "transito", "combustivel", "gasolina", "veiculo")},
    "hospital": {
        "label": "Saúde",
        "keywords": ("saude", "hospital", "doenca", "vacina", "medico", "sus", "aids", "hiv"),
    },
    "government": {
        "label": "Governo",
        "keywords": ("governo", "ministro", "ministerio", "presidente", "congresso", "senado", "lula"),
    },
    "gavel": {
        "label": "Justiça",
        "keywords": ("justica", "stf", "tribunal", "juiz", "lei", "pgr", "indiciamento", "processo"),
    },
    "ballot": {"label": "Eleição", "keywords": ("eleicao", "voto", "urna", "candidato", "eleitoral")},
    "ball": {"label": "Bola", "keywords": ("futebol", "jogo", "campeonato", "copa", "time", "esporte")},
    "book": {
        "label": "Livro",
        "keywords": ("escola", "educacao", "estudo", "universidade", "enem", "aprender"),
    },
    "police": {"label": "Polícia", "keywords": ("policia", "preso", "prisao", "crime", "operacao", "pf")},
    "cloud_rain": {"label": "Chuva", "keywords": ("chuva", "tempestade", "enchente", "clima")},
    "sun": {"label": "Sol", "keywords": ("calor", "sol", "temperatura", "seca", "verao")},
    "calendar": {"label": "Calendário", "keywords": ("prazo", "data", "ate abril", "calendario", "dia")},
    "question": {"label": "Interrogação", "keywords": ("?", "por que", "sera que", "duvida")},
    # Fase 0.7C
    "money": {
        "label": "Dinheiro",
        "keywords": (
            "dinheiro",
            "nota",
            "cedula",
            "renda",
            "imposto",
            "economizar",
            "pagar",
            "decimo terceiro",
        ),
    },
    "cart": {
        "label": "Carrinho de compras",
        "keywords": ("compras", "supermercado", "consumidor", "black friday", "loja", "alimento", "comida"),
    },
    "pill": {
        "label": "Remédio",
        "keywords": ("remedio", "medicamento", "farmacia", "comprimido", "tratamento"),
    },
    "plane": {"label": "Avião", "keywords": ("viagem", "aviao", " voo", "aeroporto", "ferias", "turismo")},
    "trophy": {
        "label": "Troféu",
        "keywords": ("campeao", "premio", "vencedor", "titulo", "ganhou", "conquista"),
    },
    "clock": {"label": "Relógio", "keywords": ("tempo", "horas", "minutos", "hora ", "atraso", "horario")},
    "email": {"label": "E-mail", "keywords": ("email", "e-mail", "caixa de entrada", "spam", "link")},
    "camera": {"label": "Câmera", "keywords": ("foto", "camera", "imagem", "gravacao", "filmagem", "selfie")},
    "rocket": {"label": "Foguete", "keywords": ("foguete", "espaco", "nasa", "lancamento", "satelite")},
    "heart": {
        "label": "Coração",
        "keywords": ("amor", "coracao", "doacao", "solidariedade", "relacionamento"),
    },
    "fire": {"label": "Fogo", "keywords": ("incendio", "fogo", "queimada", "viral", "bombando")},
    "key": {"label": "Chave", "keywords": ("chave", "acesso", "login", "conta", "segredo")},
    "graduation": {
        "label": "Formatura",
        "keywords": ("formatura", "diploma", "faculdade", "curso", "graduacao"),
    },
    "syringe": {"label": "Vacina", "keywords": ("vacina", "injecao", "dose", "imunizacao")},
    "wifi": {"label": "Wi-Fi", "keywords": ("wifi", "wi-fi", "conexao", "sinal", " 5g", "rede ")},
    # Fase 0.7E (cidade)
    "traffic_light": {
        "label": "Semáforo",
        "keywords": ("semaforo", "sinal fechado", "transito", "cruzamento", "faixa de pedestre", "multa"),
    },
    "bus": {
        "label": "Ônibus",
        "keywords": ("onibus", "transporte publico", "passagem", "tarifa", "metro", " brt"),
    },
    "building": {
        "label": "Prédio",
        "keywords": ("predio", "condominio", "apartamento", "cidade", "imobiliari", "construcao", "obra"),
    },
    "briefcase": {
        "label": "Maleta",
        "keywords": ("trabalho", "escritorio", "carreira", "vaga", "reuniao", "entrevista", "contrato"),
    },
    "street_sign": {
        "label": "Placa de rua",
        "keywords": ("placa", "endereco", " rua ", "avenida", "direcao", "caminho", "bairro"),
    },
    "coffee": {
        "label": "Café",
        "keywords": ("cafe", "manha", "cafeteria", "padaria", "pausa", "cansaco", " sono"),
    },
    # Fase 0.7D: objetos da Idade Média.
    "sword": {
        "label": "Espada",
        "world": "medieval",
        "keywords": ("espada", "batalha", "guerra", "luta", "combate", "duelo", "cavaleiro", "exercito"),
    },
    "scroll": {
        "label": "Pergaminho",
        "world": "medieval",
        "keywords": ("pergaminho", "carta", "decreto", "lei", "manuscrito", "mapa", "tratado", "historia"),
    },
    "crown": {
        "label": "Coroa",
        "world": "medieval",
        "keywords": ("coroa", " rei ", " rei,", " rei.", "rainha", "reino", "trono", "poder", "herdeiro"),
    },
    "torch": {
        "label": "Tocha",
        "world": "medieval",
        "keywords": (
            "tocha",
            "noite",
            "escuro",
            "escuridao",
            "fogo",
            "caverna",
            "masmorra",
            "lenda",
            "misterio",
        ),
    },
    "money_bag": {
        "label": "Saco de moedas",
        "world": "medieval",
        "keywords": ("moeda", "ouro", "tesouro", "imposto", "tributo", "riqueza", "dinheiro", "comercio"),
    },
    "chest": {
        "label": "Baú",
        "world": "medieval",
        "keywords": ("bau", "tesouro", "segredo", "escondid", "reliquia", "heranca"),
    },
    "crest_shield": {
        "label": "Escudo com brasão",
        "world": "medieval",
        "keywords": ("brasao", "escudo", "familia", "casa real", "dinastia", "defesa", "castelo", "honra"),
    },
    "wagon": {
        "label": "Carroça",
        "world": "medieval",
        "keywords": ("carroca", "viagem", "estrada", "mercador", "feira", "aldeia", "colheita", "transporte"),
    },
}

# Mundos ilustrados (Fase 0.7D): quem e o que aparece quando o projeto está num mundo.
# Além dos itens com ``"world"``, o elenco inclui objetos que não destoam da época.
WORLD_CASTS = {
    "medieval": {
        "characters": ("king", "queen", "knight", "peasant", "monk", "wizard"),
        "props": (
            "sword",
            "scroll",
            "crown",
            "torch",
            "money_bag",
            "chest",
            "crest_shield",
            "wagon",
            "heart",
            "fire",
            "question",
            "warning",
            "key",
            "book",
            "trophy",
        ),
        "neutral_characters": ("peasant", "knight", "monk", "queen"),
        "neutral_props": ("scroll", "crown", "torch", "chest"),
        "fallback_prop": "scroll",
        "presenter": "peasant",  # quem narra quando nada no texto indica outra pessoa
        "thinker": "wizard",  # gancho com pergunta
    }
}


# Mundos de hoje (Fase 0.7E): o cenário muda, mas o elenco é o moderno de sempre.
MODERN_WORLDS = frozenset({"city"})


def cast_world(world: str | None) -> str | None:
    """Mundo cujo elenco vale (``None`` = elenco moderno)."""
    return None if not world or world in MODERN_WORLDS else world


def characters_for(world: str | None) -> tuple[str, ...]:
    if world in WORLD_CASTS:
        return WORLD_CASTS[world]["characters"]
    return tuple(k for k, v in CHARACTERS.items() if "world" not in v)


def props_for(world: str | None) -> tuple[str, ...]:
    if world in WORLD_CASTS:
        return WORLD_CASTS[world]["props"]
    return tuple(k for k, v in PROPS.items() if "world" not in v)


LAYOUTS = {
    "title_card": "Abertura com título",
    "character_prop": "Personagem + objeto",
    "big_text": "Número/palavra em destaque",
    "prop_focus": "Objeto em destaque",
    "checklist": "Lista de itens",
    "dialogue": "Diálogo (modo história)",
    "phone_message": "Mensagem no celular (modo história)",
    "episode_open": "Abertura do episódio (modo história)",
    "continue_card": "Tela “CONTINUA…” (modo história)",
    "sources_end": "Tela final com fontes",
}

TRANSITIONS = ("pop", "slide", "zoom")

SENSITIVE_MARKERS = (
    "morte",
    "morre",
    "morreu",
    "mortos",
    "assassin",
    "estupro",
    "abuso",
    "crianca",
    "suicid",
    "tragedia",
    "desastre",
    "acidente",
    "guerra",
    "ataque",
    "terror",
    "massacre",
    "violencia",
    "tiroteio",
    "feminicidio",
)
