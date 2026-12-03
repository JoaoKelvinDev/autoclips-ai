"""Objetos próprios do Studio (SVG 300×300), mesmo traço dos personagens: cores chapadas e
contorno escuro grosso. Desenhos originais e simples, pensados para leitura rápida no celular."""

from __future__ import annotations

OUT = "#1B1B1B"
Y = "#FFD23F"
B = "#3A86FF"
G = "#06D6A0"
R = "#EF476F"
GR = "#8D99AE"
DK = "#2B2D42"
WH = "#FFFFFF"
W = 10


def _s(fill: str, sw: int = W) -> str:
    return f'fill="{fill}" stroke="{OUT}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"'


def _line(sw: int = W) -> str:
    return f'fill="none" stroke="{OUT}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"'


PROPS: dict[str, str] = {
    "padlock": (
        f'<path d="M95 135 V95 A55 55 0 0 1 205 95 V135" fill="none" stroke="{OUT}" stroke-width="34"/>'
        f'<path d="M95 135 V95 A55 55 0 0 1 205 95 V135" fill="none" stroke="{GR}" stroke-width="18"/>'
        f'<rect x="60" y="130" width="180" height="140" rx="26" {_s(Y)}/>'
        f'<circle cx="150" cy="190" r="16" fill="{OUT}"/><rect x="143" y="195" width="14" height="40" rx="7" fill="{OUT}"/>'
    ),
    "shield": (
        f'<path d="M150 30 L250 70 V150 C250 215 205 255 150 275 C95 255 50 215 50 150 V70 Z" {_s(B)}/>'
        f'<path d="M105 152 L138 186 L198 118" {_line(18).replace(OUT, WH)}/>'
    ),
    "phone": (
        f'<rect x="85" y="25" width="130" height="250" rx="26" {_s(DK)}/>'
        f'<rect x="102" y="55" width="96" height="175" rx="10" fill="{B}"/>'
        f'<rect x="116" y="80" width="68" height="16" rx="8" fill="{WH}"/><rect x="116" y="108" width="50" height="16" rx="8" fill="{WH}"/>'
        f'<circle cx="150" cy="252" r="9" fill="{WH}"/>'
    ),
    "laptop": (
        f'<rect x="60" y="60" width="180" height="125" rx="14" {_s(DK)}/>'
        f'<rect x="76" y="76" width="148" height="93" rx="6" fill="{B}"/>'
        f'<path d="M30 200 H270 L250 240 H50 Z" {_s(GR)}/>'
        f'<rect x="96" y="98" width="70" height="12" rx="6" fill="{WH}"/><rect x="96" y="122" width="100" height="12" rx="6" fill="{WH}"/>'
    ),
    "coin": (
        f'<ellipse cx="150" cy="230" rx="95" ry="32" {_s(Y)}/>'
        f'<rect x="55" y="170" width="190" height="60" {_s(Y)}/><ellipse cx="150" cy="170" rx="95" ry="32" {_s(Y)}/>'
        f'<ellipse cx="150" cy="120" rx="95" ry="32" {_s(Y)}/><rect x="55" y="80" width="190" height="40" fill="{Y}"/>'
        f'<path d="M55 80 V120 M245 80 V120" {_line()}/><ellipse cx="150" cy="80" rx="95" ry="32" {_s(Y)}/>'
        f'<text x="150" y="96" font-size="46" font-weight="900" text-anchor="middle" fill="{OUT}" font-family="Arial">$</text>'
    ),
    "bank": (
        f'<path d="M40 105 L150 40 L260 105 Z" {_s(GR)}/>'
        + "".join(f'<rect x="{x}" y="115" width="30" height="115" {_s(WH)}/>' for x in (62, 112, 162, 212))
        + f'<rect x="30" y="230" width="240" height="34" rx="6" {_s(GR)}/>'
    ),
    "chart_up": (
        f'<path d="M40 40 V260 H265" {_line()}/>'
        + "".join(
            f'<rect x="{x}" y="{y}" width="38" height="{250 - y}" rx="6" {_s(c)}/>'
            for x, y, c in ((65, 190, B), (120, 150, B), (175, 105, G))
        )
        + f'<path d="M60 160 L130 110 L170 130 L245 55" {_line(14).replace(OUT, R)}/>'
        + f'<path d="M210 52 L250 50 L248 90" {_line(14).replace(OUT, R)}/>'
    ),
    "chart_down": (
        f'<path d="M40 40 V260 H265" {_line()}/>'
        + "".join(
            f'<rect x="{x}" y="{y}" width="38" height="{250 - y}" rx="6" {_s(c)}/>'
            for x, y, c in ((65, 105, B), (120, 150, B), (175, 190, R))
        )
        + f'<path d="M60 70 L130 120 L170 105 L245 185" {_line(14).replace(OUT, R)}/>'
        + f'<path d="M208 190 L248 190 L246 150" {_line(14).replace(OUT, R)}/>'
    ),
    "newspaper": (
        f'<rect x="50" y="45" width="200" height="215" rx="12" {_s(WH)}/>'
        f'<rect x="72" y="70" width="156" height="34" rx="6" fill="{OUT}"/>'
        f'<rect x="72" y="122" width="70" height="70" rx="6" fill="{B}"/>'
        + "".join(
            f'<rect x="155" y="{y}" width="73" height="10" rx="5" fill="{GR}"/>' for y in (124, 146, 168)
        )
        + "".join(f'<rect x="72" y="{y}" width="156" height="10" rx="5" fill="{GR}"/>' for y in (208, 228))
    ),
    "megaphone": (
        f'<path d="M60 125 L190 60 V240 L60 175 Z" {_s(R)}/>'
        f'<rect x="35" y="118" width="40" height="64" rx="10" {_s(Y)}/>'
        f'<path d="M85 175 L100 240 H130 L118 185" {_s(GR)}/>'
        f'<path d="M215 110 Q240 150 215 190 M235 85 Q275 150 235 215" {_line()}/>'
    ),
    "warning": (
        f'<path d="M150 35 L270 255 H30 Z" {_s(Y)}/>'
        f'<rect x="138" y="105" width="24" height="90" rx="12" fill="{OUT}"/><circle cx="150" cy="222" r="14" fill="{OUT}"/>'
    ),
    "check": (
        f'<circle cx="150" cy="150" r="115" {_s(G)}/>'
        f'<path d="M95 152 L135 192 L210 110" {_line(22).replace(OUT, WH)}/>'
    ),
    "lightbulb": (
        f'<path d="M150 30 C85 30 60 85 75 125 C88 158 110 170 112 205 H188 C190 170 212 158 225 125 C240 85 215 30 150 30 Z" {_s(Y)}/>'
        f'<rect x="110" y="205" width="80" height="50" rx="10" {_s(GR)}/>'
        f'<path d="M115 225 H185" {_line(8)}/><path d="M128 270 H172" {_line(12)}/>'
        f'<path d="M130 120 L150 160 L170 120" {_line(8)}/>'
    ),
    "globe": (
        f'<circle cx="150" cy="150" r="115" {_s(B)}/>'
        f'<path d="M100 75 C130 95 95 125 125 140 C150 150 130 185 150 210 C110 210 85 170 90 135 Z" {_s(G, 8)}/>'
        f'<path d="M185 60 C215 85 230 120 220 150 C200 140 190 110 170 100 Z" {_s(G, 8)}/>'
        f'<path d="M190 175 C215 175 220 205 200 225 C185 215 178 195 190 175 Z" {_s(G, 8)}/>'
    ),
    "house": (
        f'<path d="M40 150 L150 50 L260 150 Z" {_s(R)}/>'
        f'<rect x="70" y="145" width="160" height="120" {_s(Y)}/>'
        f'<rect x="130" y="190" width="44" height="75" rx="6" {_s(B)}/><rect x="88" y="170" width="32" height="32" rx="4" {_s(WH, 7)}/>'
    ),
    "car": (
        f'<path d="M30 190 V150 Q35 128 60 125 L95 80 Q102 72 115 72 H190 Q202 72 210 82 L240 125 Q268 130 272 155 V190 Z" {_s(R)}/>'
        f'<path d="M110 90 H150 V125 H82 Z M162 90 H198 L222 125 H162 Z" {_s(WH, 7)}/>'
        f'<circle cx="85" cy="195" r="28" {_s(DK)}/><circle cx="215" cy="195" r="28" {_s(DK)}/>'
        f'<circle cx="85" cy="195" r="10" fill="{GR}"/><circle cx="215" cy="195" r="10" fill="{GR}"/>'
    ),
    "hospital": (
        f'<rect x="45" y="45" width="210" height="210" rx="34" {_s(WH)}/>'
        f'<path d="M125 85 H175 V125 H215 V175 H175 V215 H125 V175 H85 V125 H125 Z" {_s(R)}/>'
    ),
    "government": (
        f'<path d="M80 115 A70 70 0 0 1 220 115 Z" {_s(WH)}/><rect x="145" y="25" width="10" height="25" fill="{OUT}"/>'
        f'<rect x="55" y="112" width="190" height="20" {_s(GR)}/>'
        + "".join(f'<rect x="{x}" y="132" width="24" height="100" {_s(WH, 7)}/>' for x in (70, 113, 156, 199))
        + f'<rect x="40" y="230" width="220" height="32" rx="6" {_s(GR)}/>'
    ),
    "gavel": (
        f'<g transform="rotate(-35 150 150)"><rect x="80" y="70" width="140" height="62" rx="14" {_s("#B5651D")}/>'
        f'<rect x="140" y="128" width="22" height="130" rx="10" {_s("#8B4513")}/></g>'
        f'<rect x="150" y="235" width="120" height="30" rx="8" {_s("#8B4513")}/>'
    ),
    "ballot": (
        f'<rect x="110" y="30" width="90" height="110" rx="8" {_s(WH)}/>'
        f'<path d="M128 80 L148 100 L182 62" {_line(12).replace(OUT, G)}/>'
        f'<rect x="50" y="120" width="200" height="145" rx="16" {_s(B)}/><rect x="95" y="118" width="110" height="16" rx="8" fill="{OUT}"/>'
    ),
    "ball": (
        f'<circle cx="150" cy="150" r="115" {_s(WH)}/>'
        f'<path d="M150 105 L192 136 L176 186 H124 L108 136 Z" fill="{OUT}"/>'
        f'<path d="M150 105 V45 M192 136 L250 115 M176 186 L210 240 M124 186 L90 240 M108 136 L50 115" {_line(8)}/>'
    ),
    "book": (
        f'<path d="M150 70 Q100 45 40 60 V245 Q100 230 150 255 Z" {_s(B)}/>'
        f'<path d="M150 70 Q200 45 260 60 V245 Q200 230 150 255 Z" {_s(B)}/>'
        f'<path d="M150 70 V255" {_line()}/>'
        + "".join(
            f'<path d="M{a} {y} Q{(a + b) / 2} {y - 10} {b} {y}" {_line(6).replace(OUT, WH)}/>'
            for a, b, y in ((65, 130, 110), (65, 130, 145), (170, 235, 110), (170, 235, 145))
        )
    ),
    "police": (
        f'<path d="M150 30 L180 95 L250 100 L195 145 L215 215 L150 175 L85 215 L105 145 L50 100 L120 95 Z" {_s(Y)}/>'
        f'<circle cx="150" cy="135" r="30" {_s(B, 8)}/>'
        f'<rect x="95" y="225" width="110" height="34" rx="8" {_s(B, 8)}/>'
    ),
    "cloud_rain": (
        f'<path d="M80 170 A50 50 0 0 1 95 75 A65 65 0 0 1 215 85 A45 45 0 0 1 225 170 Z" {_s(WH)}/>'
        + "".join(f'<path d="M{x} 195 L{x - 12} 235" {_line(12).replace(OUT, B)}/>' for x in (105, 150, 195))
    ),
    "sun": (
        "".join(
            f'<rect x="140" y="20" width="20" height="50" rx="10" {_s(Y, 7)} transform="rotate({a} 150 150)"/>'
            for a in range(0, 360, 45)
        )
        + f'<circle cx="150" cy="150" r="72" {_s(Y)}/>'
        + f'<path d="M120 160 Q150 185 180 160" {_line(8)}/><circle cx="128" cy="135" r="8" fill="{OUT}"/><circle cx="172" cy="135" r="8" fill="{OUT}"/>'
    ),
    "calendar": (
        f'<rect x="45" y="60" width="210" height="200" rx="20" {_s(WH)}/>'
        f'<path d="M45 80 Q45 60 65 60 H235 Q255 60 255 80 V115 H45 Z" {_s(R)}/>'
        f'<rect x="90" y="35" width="18" height="50" rx="9" {_s(GR, 7)}/><rect x="192" y="35" width="18" height="50" rx="9" {_s(GR, 7)}/>'
        + "".join(
            f'<rect x="{x}" y="{y}" width="30" height="26" rx="5" fill="{c}"/>'
            for x, y, c in (
                (75, 140, GR),
                (135, 140, GR),
                (195, 140, GR),
                (75, 190, GR),
                (135, 190, Y),
                (195, 190, GR),
            )
        )
    ),
    "question": (
        f'<circle cx="150" cy="150" r="115" {_s(B)}/>'
        f'<path d="M110 115 Q112 70 152 70 Q195 70 195 110 Q195 135 165 148 Q150 155 150 180" {_line(26).replace(OUT, WH)}/>'
        f'<circle cx="150" cy="222" r="16" fill="{WH}"/>'
    ),
}


# --- Fase 0.7C: mais objetos -------------------------------------------------------------------
PROPS.update(
    {
        "money": (
            f'<rect x="45" y="95" width="200" height="110" rx="12" transform="rotate(-10 145 150)" {_s("#52B788")}/>'
            f'<rect x="60" y="110" width="200" height="110" rx="12" {_s("#74C69D")}/>'
            f'<circle cx="160" cy="165" r="30" {_s(WH, 8)}/>'
            f'<text x="160" y="182" font-size="44" font-weight="900" text-anchor="middle" fill="{OUT}" font-family="Arial">$</text>'
            f'<circle cx="88" cy="137" r="9" fill="{OUT}"/><circle cx="232" cy="193" r="9" fill="{OUT}"/>'
        ),
        "cart": (
            f'<path d="M30 60 H75 L105 200 H235 L260 95 H85" {_line(14)}/>'
            f'<path d="M92 95 H258 L238 180 H108 Z" {_s(B)}/>'
            f'<path d="M140 95 V180 M190 95 V180" {_line(8)}/>'
            f'<circle cx="120" cy="240" r="22" {_s(DK)}/><circle cx="220" cy="240" r="22" {_s(DK)}/>'
        ),
        "pill": (
            f'<g transform="rotate(-35 150 150)">'
            f'<rect x="55" y="110" width="190" height="80" rx="40" {_s(WH)}/>'
            f'<path d="M150 110 H205 A40 40 0 0 1 205 190 H150 Z" {_s(R)}/>'
            f"</g>"
            f'<circle cx="230" cy="230" r="34" {_s(Y)}/><path d="M206 230 H254" {_line(8)}/>'
        ),
        "plane": (
            f'<path d="M40 165 L250 120 Q285 115 280 140 Q275 160 245 165 L60 195 Z" {_s(WH)}/>'
            f'<path d="M150 145 L110 70 L140 66 L200 138 Z" {_s(B)}/>'
            f'<path d="M150 178 L120 245 L150 247 L200 172 Z" {_s(B)}/>'
            f'<path d="M58 165 L40 115 L65 112 L90 160 Z" {_s(R)}/>'
            + "".join(
                f'<circle cx="{x}" cy="{y}" r="7" fill="{B}"/>'
                for x, y in ((185, 145), (210, 140), (235, 135))
            )
        ),
        "trophy": (
            f'<path d="M95 45 H205 V115 C205 160 180 180 150 182 C120 180 95 160 95 115 Z" {_s(Y)}/>'
            f'<path d="M95 70 H55 C50 120 75 140 100 140 M205 70 H245 C250 120 225 140 200 140" {_line(12)}/>'
            f'<rect x="135" y="180" width="30" height="40" {_s(Y)}/>'
            f'<rect x="95" y="218" width="110" height="38" rx="8" {_s(DK)}/>'
            f'<path d="M150 82 L158 100 L178 102 L163 115 L167 135 L150 125 L133 135 L137 115 L122 102 L142 100 Z" fill="{WH}"/>'
        ),
        "clock": (
            f'<circle cx="150" cy="150" r="115" {_s(WH)}/>'
            + "".join(
                f'<rect x="145" y="45" width="10" height="24" rx="5" fill="{OUT}" transform="rotate({a} 150 150)"/>'
                for a in range(0, 360, 30)
            )
            + f'<path d="M150 150 V90 M150 150 L195 172" {_line(14)}/>'
            + f'<circle cx="150" cy="150" r="12" fill="{R}"/>'
        ),
        "email": (
            f'<rect x="35" y="70" width="230" height="160" rx="16" {_s(WH)}/>'
            f'<path d="M40 78 L150 165 L260 78" {_line(10)}/>'
            f'<circle cx="245" cy="75" r="30" {_s(R)}/>'
            f'<text x="245" y="89" font-size="40" font-weight="900" text-anchor="middle" fill="{WH}" font-family="Arial">1</text>'
        ),
        "camera": (
            f'<rect x="35" y="85" width="230" height="160" rx="22" {_s(DK)}/>'
            f'<path d="M100 85 L120 55 H180 L200 85" {_s(GR)}/>'
            f'<circle cx="150" cy="165" r="58" {_s(GR)}/><circle cx="150" cy="165" r="36" {_s(B)}/>'
            f'<circle cx="138" cy="152" r="10" fill="{WH}"/><circle cx="232" cy="112" r="10" fill="{Y}"/>'
        ),
        "rocket": (
            f'<path d="M150 25 C205 70 210 150 190 215 H110 C90 150 95 70 150 25 Z" {_s(WH)}/>'
            f'<circle cx="150" cy="115" r="26" {_s(B)}/>'
            f'<path d="M110 160 L70 215 L112 212 Z M190 160 L230 215 L188 212 Z" {_s(R)}/>'
            f'<path d="M122 215 Q150 290 178 215 Z" {_s(Y)}/>'
            f'<path d="M138 215 Q150 255 162 215 Z" fill="#F77F00"/>'
        ),
        "heart": (
            f'<path d="M150 255 C60 195 35 150 45 110 C55 65 115 55 150 105 C185 55 245 65 255 110 C265 150 240 195 150 255 Z" {_s(R)}/>'
            f'<path d="M85 110 Q90 85 115 82" {_line(12).replace(OUT, WH)}/>'
        ),
        "fire": (
            f'<path d="M150 25 C180 80 245 110 235 185 C228 240 190 270 150 270 C105 270 65 240 65 185 C65 140 95 120 105 85 C125 110 125 135 140 140 C140 100 130 60 150 25 Z" {_s("#F77F00")}/>'
            f'<path d="M150 135 C170 170 195 185 190 220 C186 248 170 262 150 262 C126 262 110 245 110 220 C110 195 130 185 150 135 Z" {_s(Y, 8)}/>'
        ),
        "key": (
            f'<circle cx="95" cy="150" r="58" {_s(Y)}/><circle cx="95" cy="150" r="22" {_s(DK, 8)}/>'
            f'<rect x="145" y="133" width="125" height="34" rx="10" {_s(Y)}/>'
            f'<rect x="215" y="160" width="20" height="40" rx="5" {_s(Y, 8)}/><rect x="245" y="160" width="20" height="30" rx="5" {_s(Y, 8)}/>'
        ),
        "graduation": (
            f'<path d="M85 145 V200 C110 230 190 230 215 200 V145 L150 172 Z" {_s("#5A6378")}/>'
            f'<path d="M150 60 L275 115 L150 170 L25 115 Z" {_s("#6C7A96")}/>'
            f'<path d="M250 125 V200" {_line(8)}/><circle cx="250" cy="210" r="14" {_s(Y, 6)}/>'
        ),
        "syringe": (
            f'<g transform="rotate(-40 150 150)">'
            f'<rect x="70" y="120" width="140" height="60" rx="10" {_s(WH)}/>'
            f'<rect x="78" y="128" width="80" height="44" rx="6" fill="{B}"/>'
            f'<rect x="210" y="138" width="40" height="24" rx="4" {_s(GR, 8)}/>'
            f'<path d="M250 150 H290" {_line(8)}/>'
            f'<path d="M70 150 H25 M25 115 V185" {_line(16)}/>'
            + "".join(f'<path d="M{x} 120 V140" {_line(6)}/>' for x in (100, 125, 150, 175))
            + "</g>"
        ),
        # Idade Média (Fase 0.7D)
        "sword": (
            f'<g transform="rotate(-35 150 150)">'
            f'<path d="M138 20 L162 20 L166 190 L150 214 L134 190 Z" {_s("#DEE2E6")}/>'
            f'<path d="M150 30 V196" stroke="{GR}" stroke-width="6"/>'
            f'<rect x="88" y="190" width="124" height="24" rx="10" {_s(Y)}/>'
            f'<rect x="138" y="212" width="24" height="56" rx="8" {_s("#6C584C")}/>'
            f'<circle cx="150" cy="278" r="16" {_s(Y)}/>'
            "</g>"
        ),
        "scroll": (
            f'<rect x="70" y="60" width="160" height="180" {_s("#F1E3C6")}/>'
            f'<rect x="50" y="40" width="200" height="34" rx="17" {_s("#D4A373")}/>'
            f'<rect x="50" y="226" width="200" height="34" rx="17" {_s("#D4A373")}/>'
            + "".join(
                f'<rect x="94" y="{y}" width="{w}" height="10" rx="5" fill="#B08968"/>'
                for y, w in ((100, 112), (124, 96), (148, 112), (172, 70))
            )
            + f'<circle cx="190" cy="198" r="16" {_s(R, 6)}/>'
        ),
        "crown": (
            f'<path d="M45 230 L60 90 L110 160 L150 60 L190 160 L240 90 L255 230 Z" {_s(Y)}/>'
            f'<rect x="40" y="210" width="220" height="44" rx="10" {_s(Y)}/>'
            + "".join(
                f'<circle cx="{x}" cy="232" r="12" {_s(c, 5)}/>' for x, c in ((90, R), (150, B), (210, G))
            )
            + "".join(
                f'<circle cx="{x}" cy="{y}" r="12" {_s(WH, 5)}/>' for x, y in ((60, 84), (150, 52), (240, 84))
            )
        ),
        "torch": (
            f'<path d="M128 140 H172 L160 280 H140 Z" {_s("#7F5539")}/>'
            f'<rect x="116" y="126" width="68" height="26" rx="8" {_s(GR)}/>'
            f'<path d="M150 20 C190 60 205 95 190 125 H110 C95 95 110 60 150 20 Z" {_s("#F77F00")}/>'
            f'<path d="M150 62 C170 85 176 104 168 125 H132 C124 104 130 85 150 62 Z" fill="{Y}"/>'
        ),
        "money_bag": (
            f'<path d="M110 95 C40 140 45 270 150 270 C255 270 260 140 190 95 Z" {_s("#D4A373")}/>'
            f'<path d="M115 95 L95 45 Q150 70 205 45 L185 95 Z" {_s("#D4A373")}/>'
            f'<path d="M105 98 H195" {_line(14).replace(OUT, "#7F5539")}/>'
            f'<circle cx="150" cy="190" r="40" {_s(Y, 8)}/>'
            f'<text x="150" y="206" font-size="44" font-weight="900" text-anchor="middle" fill="{OUT}" font-family="Arial">$</text>'
        ),
        "chest": (
            f'<path d="M45 140 Q45 70 150 70 Q255 70 255 140 Z" {_s("#9C6644")}/>'
            f'<rect x="45" y="140" width="210" height="120" rx="10" {_s("#7F5539")}/>'
            f'<path d="M45 140 H255 M95 72 V260 M205 72 V260" {_line(10)}/>'
            f'<rect x="128" y="120" width="44" height="56" rx="8" {_s(Y, 7)}/>'
            f'<circle cx="150" cy="142" r="7" fill="{OUT}"/>'
            + "".join(
                f'<circle cx="{x}" cy="{y}" r="13" {_s(Y, 5)}/>' for x, y in ((110, 66), (150, 52), (190, 66))
            )
        ),
        "crest_shield": (
            f'<path d="M150 30 L255 60 V150 C255 220 210 258 150 278 C90 258 45 220 45 150 V60 Z" {_s("#1D4E89")}/>'
            f'<path d="M150 30 V278 M45 140 H255" stroke="{Y}" stroke-width="16"/>'
            f'<path d="M150 30 L255 60 V150 C255 220 210 258 150 278 C90 258 45 220 45 150 V60 Z" fill="none" stroke="{OUT}" stroke-width="{W}" stroke-linejoin="round"/>'
            f'<circle cx="150" cy="140" r="34" {_s(R, 8)}/>'
        ),
        "wagon": (
            f'<path d="M30 120 H245 L230 200 H45 Z" {_s("#BC6C25")}/>'
            f'<path d="M60 120 V200 M110 120 V200 M160 120 V200 M210 120 V200" {_line(7)}/>'
            f'<path d="M50 95 Q90 60 130 95 Q170 60 210 95" fill="#74C69D" stroke="{OUT}" stroke-width="7"/>'
            f'<path d="M245 150 H290" {_line(10)}/>'
            + "".join(
                f'<circle cx="{x}" cy="225" r="38" {_s("#7F5539")}/><circle cx="{x}" cy="225" r="10" fill="{OUT}"/>'
                f'<path d="M{x - 38} 225 H{x + 38} M{x} 187 V263" {_line(6)}/>'
                for x in (85, 195)
            )
        ),
        # Cidade (Fase 0.7E)
        "traffic_light": (
            f'<rect x="136" y="210" width="28" height="80" {_s(GR, 8)}/>'
            f'<rect x="95" y="10" width="110" height="210" rx="22" {_s(DK)}/>'
            + "".join(
                f'<circle cx="150" cy="{cy}" r="26" {_s(c, 6)}/>'
                for cy, c in ((52, "#E63946"), (115, "#5C4D1F"), (178, "#0B5D4B"))
            )
        ),
        "bus": (
            f'<rect x="20" y="70" width="260" height="150" rx="24" {_s(Y)}/>'
            + "".join(
                f'<rect x="{x}" y="92" width="50" height="50" rx="8" {_s("#CAF0F8", 7)}/>'
                for x in (42, 102, 162)
            )
            + f'<rect x="222" y="92" width="40" height="100" rx="6" {_s("#CAF0F8", 7)}/>'
            f'<path d="M20 165 H280" {_line(8)}/>'
            f'<rect x="248" y="200" width="22" height="14" rx="4" fill="#FFE8A3"/>'
            + "".join(
                f'<circle cx="{x}" cy="225" r="30" {_s(DK)}/><circle cx="{x}" cy="225" r="11" fill="{GR}"/>'
                for x in (80, 220)
            )
        ),
        "building": (
            f'<rect x="70" y="30" width="160" height="250" {_s("#8ECAE6")}/>'
            f'<rect x="60" y="20" width="180" height="22" {_s(GR, 7)}/>'
            + "".join(
                f'<rect x="{x}" y="{y}" width="30" height="34" rx="4" {_s("#FFE8A3" if (x + y) % 3 else WH, 6)}/>'
                for y in (60, 115, 170)
                for x in (92, 135, 178)
            )
            + f'<rect x="128" y="222" width="44" height="58" rx="4" {_s(DK, 7)}/>'
        ),
        "briefcase": (
            f'<path d="M115 90 V65 Q115 50 130 50 H170 Q185 50 185 65 V90" fill="none" stroke="{OUT}" stroke-width="16"/>'
            f'<rect x="40" y="90" width="220" height="160" rx="22" {_s("#7F5539")}/>'
            f'<path d="M40 150 H260" {_line(8)}/>'
            f'<rect x="132" y="136" width="36" height="30" rx="6" {_s(Y, 7)}/>'
        ),
        "street_sign": (
            f'<rect x="138" y="120" width="24" height="170" {_s(GR, 8)}/>'
            f'<rect x="30" y="30" width="240" height="100" rx="14" {_s("#2A9D8F")}/>'
            f'<rect x="44" y="44" width="212" height="72" rx="8" fill="none" stroke="{WH}" stroke-width="6"/>'
            f'<path d="M80 80 H200 M170 56 L204 80 L170 104" fill="none" stroke="{WH}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>'
        ),
        "coffee": (
            f'<path d="M110 70 Q90 45 110 25 M150 70 Q130 45 150 25 M190 70 Q170 45 190 25" fill="none" stroke="{GR}" stroke-width="10" stroke-linecap="round"/>'
            f'<path d="M215 130 Q270 130 265 180 Q260 220 205 215" fill="none" stroke="{OUT}" stroke-width="26"/>'
            f'<path d="M215 130 Q270 130 265 180 Q260 220 205 215" fill="none" stroke="{WH}" stroke-width="12"/>'
            f'<path d="M60 95 H240 L222 255 Q220 270 205 270 H95 Q80 270 78 255 Z" {_s(WH)}/>'
            f'<path d="M66 125 H234" stroke="#E63946" stroke-width="16"/>'
            f'<path d="M60 95 H240 L222 255 Q220 270 205 270 H95 Q80 270 78 255 Z" fill="none" stroke="{OUT}" stroke-width="{W}" stroke-linejoin="round"/>'
            f'<ellipse cx="150" cy="96" rx="88" ry="12" fill="#6F4518"/>'
        ),
        "wifi": (
            f'<path d="M40 130 Q150 30 260 130" {_line(26)}/>'
            f'<path d="M40 130 Q150 30 260 130" fill="none" stroke="{B}" stroke-width="12" stroke-linecap="round"/>'
            f'<path d="M80 172 Q150 105 220 172" {_line(26)}/>'
            f'<path d="M80 172 Q150 105 220 172" fill="none" stroke="{B}" stroke-width="12" stroke-linecap="round"/>'
            f'<path d="M118 212 Q150 182 182 212" {_line(26)}/>'
            f'<path d="M118 212 Q150 182 182 212" fill="none" stroke="{B}" stroke-width="12" stroke-linecap="round"/>'
            f'<circle cx="150" cy="248" r="20" {_s(B)}/>'
        ),
    }
)


def prop_svg(key: str, *, size: int = 300) -> str:
    body = PROPS.get(key, PROPS["question"])
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300" width="{size}" height="{size}">{body}</svg>'
