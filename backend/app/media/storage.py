"""Armazenamento local privado dos projetos.

Layout: ``storage/projects/<project_id>/<arquivo>``. O ``storage_key`` gravado no banco é
relativo (``projects/<id>/original.mp4``); a API nunca devolve caminhos absolutos.
"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from app.core.config import get_settings


class StorageError(Exception):
    pass


def _root() -> Path:
    return get_settings().storage_path.resolve()


def project_dir(project_id: str, *, create: bool = True) -> Path:
    # O ID vem do banco, mas validamos o formato para impedir path traversal de qualquer forma.
    try:
        uuid.UUID(project_id)
    except ValueError as exc:
        raise StorageError("ID de projeto inválido") from exc
    path = _root() / "projects" / project_id
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def storage_key_for(path: Path) -> str:
    resolved = path.resolve()
    root = _root()
    if not resolved.is_relative_to(root):
        raise StorageError("Arquivo fora do storage")
    return resolved.relative_to(root).as_posix()


def resolve_key(storage_key: str) -> Path:
    root = _root()
    path = (root / storage_key).resolve()
    if not path.is_relative_to(root):
        raise StorageError("Chave de storage inválida")
    return path


def delete_project_files(project_id: str) -> None:
    path = project_dir(project_id, create=False)
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
