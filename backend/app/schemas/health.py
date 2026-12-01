from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class LiveResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ComponentCheck(BaseModel):
    name: str
    ok: bool
    required: bool
    detail: str


class ReadyResponse(BaseModel):
    status: Literal["ok", "degraded", "error"]
    environment: str
    database: Literal["sqlite", "postgresql", "other"]
    job_backend: str
    paid_generation_enabled: bool
    checks: list[ComponentCheck]
