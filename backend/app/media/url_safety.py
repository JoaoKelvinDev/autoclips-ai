"""Validação de URLs de mídia contra SSRF (spec §4.3).

* Só ``http``/``https`` (``https`` preferencial); sem usuário/senha na URL.
* Bloqueia ``localhost``, IPs privados, loopback, link-local, multicast, reservados e
  não especificados — inclusive quando o nome resolve para eles via DNS.
* A validação é repetida em cada redirecionamento durante o download.

Limitação conhecida: entre a resolução do DNS aqui e a conexão do cliente HTTP existe uma
janela (DNS rebinding). Repetir a checagem a cada salto reduz, mas não elimina, esse risco.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from app.media.errors import SourceError

_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def _is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def resolve_host(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as exc:
        raise SourceError("dns_error", "Não foi possível encontrar o endereço deste link.") from exc
    return sorted({info[4][0] for info in infos})


def validate_public_url(url: str, *, resolver=resolve_host) -> str:  # noqa: ANN001
    """Devolve a URL normalizada ou lança ``SourceError``."""
    url = (url or "").strip()
    if len(url) > 2048:
        raise SourceError("invalid_url", "Link longo demais.")
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise SourceError("invalid_url", "Link inválido.") from exc
    if parts.scheme not in ("http", "https"):
        raise SourceError("unsupported_scheme", "Use um link que comece com https://.")
    if parts.username or parts.password:
        raise SourceError("invalid_url", "Links com usuário/senha não são aceitos.")
    host = (parts.hostname or "").strip(".").lower()
    if not host:
        raise SourceError("invalid_url", "Link sem domínio.")
    if host in _BLOCKED_HOSTS or host.endswith((".localhost", ".local", ".internal")):
        raise SourceError(
            "blocked_destination", "Links para endereços locais ou internos não são permitidos."
        )
    try:
        if parts.port is not None and parts.port not in (80, 443):
            raise SourceError("blocked_destination", "Portas fora do padrão web não são permitidas.")
    except ValueError as exc:
        raise SourceError("invalid_url", "Porta inválida no link.") from exc

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    addresses = [str(literal)] if literal else resolver(host)
    if not addresses:
        raise SourceError("dns_error", "Não foi possível encontrar o endereço deste link.")
    for addr in addresses:
        if not _is_public(ipaddress.ip_address(addr.split("%")[0])):
            raise SourceError(
                "blocked_destination", "Links para endereços locais ou internos não são permitidos."
            )
    return url


def host_matches(url: str, domains: list[str]) -> bool:
    host = (urlsplit(url).hostname or "").lower().strip(".")
    return any(host == d or host.endswith("." + d) for d in domains)
