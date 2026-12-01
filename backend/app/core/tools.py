"""Verificação de dependências nativas (FFmpeg/ffprobe).

Processos externos são sempre chamados com lista de argumentos, nunca via shell.
"""

from __future__ import annotations

import shutil
import subprocess  # noqa: S404


def binary_version(binary: str, timeout: float = 5.0) -> tuple[bool, str]:
    path = shutil.which(binary)
    if path is None:
        return False, "não encontrado no PATH"
    try:
        result = subprocess.run(  # noqa: S603
            [path, "-version"], capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"falha ao executar: {type(exc).__name__}"
    if result.returncode != 0:
        return False, f"código de saída {result.returncode}"
    first_line = (result.stdout or "").splitlines()[0] if result.stdout else ""
    # Ex.: "ffmpeg version 7.1-full_build ..." -> "7.1-full_build"
    parts = first_line.split()
    version = parts[2] if len(parts) >= 3 else "desconhecida"
    return True, version
