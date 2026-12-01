"""Isola os testes: banco SQLite e storage em diretório temporário."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="autoclips-test-"))
os.environ["APP_ENV"] = "test"
os.environ["JOB_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = str(_tmp / "storage")
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
