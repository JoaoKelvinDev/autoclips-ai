"""Erro de origem de mídia com código estável e mensagem segura para o usuário."""

from __future__ import annotations


class SourceError(Exception):
    def __init__(self, code: str, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class CancelledError(Exception):
    """O usuário cancelou o job; interrompe a etapa atual com segurança."""
