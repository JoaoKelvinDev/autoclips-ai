"""Normalização de texto e URL para deduplicação e agrupamento de matérias."""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Parâmetros de rastreamento removidos da URL canônica.
_TRACKING_PREFIXES = ("utm_", "mc_", "pk_", "hsa_")
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "igshid",
    "xtor",
    "ref",
    "ref_src",
    "cmpid",
    "origin",
    "ito",
    "_ga",
    "spm",
    "s_cid",
    "from",
}

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")

# Palavras sem valor para identificar o assunto (português + termos de manchete).
STOPWORDS = frozenset(
    """
    a o as os um uma uns umas de da do das dos em na no nas nos por para pra pelo pela pelos pelas
    com sem sob sobre entre ate apos ante e ou mas que se ao aos a s seu sua seus suas ele ela eles
    elas isso isto esse essa este esta aquele aquela ja nao sim mais menos muito muita muitos muitas
    como quando onde qual quais quem porque pois tambem foi ser sao era sera tem ter teve vai vao
    fica diz dizem afirma veja video videos ao vivo hoje ontem amanha agora apos novo nova novos novas
    sobre depois antes contra ha the and for
    """.split()
)


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = _TAG_RE.sub(" ", html.unescape(value))
    return _SPACE_RE.sub(" ", html.unescape(text)).strip()


def excerpt(value: str | None, limit: int = 280) -> str | None:
    """Trecho curto (metadado do feed), nunca o texto integral da matéria."""
    text = strip_html(value)
    if not text:
        return None
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def canonicalize_url(url: str) -> str | None:
    """Remove rastreamento e fragmento; exige http(s). Devolve None para URL inválida."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith(_TRACKING_PREFIXES)
    ]
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", netloc, path, urlencode(query), ""))


def domain_of(url: str) -> str | None:
    try:
        host = urlsplit(url).netloc.lower()
    except ValueError:
        return None
    return host[4:] if host.startswith("www.") else host or None


def fold(text: str) -> str:
    """Minúsculas sem acentos."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def tokens(text: str) -> frozenset[str]:
    """Termos significativos da manchete (sem acento, sem stopwords, plural simples removido)."""
    result = set()
    for word in _WORD_RE.findall(fold(text)):
        if len(word) < 3 or word in STOPWORDS or word.isdigit() and len(word) < 4:
            continue
        if len(word) > 4 and word.endswith("s"):
            word = word[:-1]
        result.add(word)
    return frozenset(result)


def content_hash(title: str, summary: str | None) -> str:
    """Mesmo texto (manchete + início do excerto) = mesma matéria republicada."""
    base = " ".join(sorted(tokens(title))) + "|" + fold(strip_html(summary or ""))[:160]
    return hashlib.sha256(base.encode("utf-8")).hexdigest()
