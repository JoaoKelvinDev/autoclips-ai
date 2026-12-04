"""capas dos cortes (Fase C-3)

Revision ID: 0012_clip_covers
Revises: 0011_publishing_direct
Create Date: 2026-12-04 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_clip_covers"
down_revision: str | None = "0011_publishing_direct"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("clips") as batch:
        batch.add_column(sa.Column("cover_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))


def downgrade() -> None:
    with op.batch_alter_table("clips") as batch:
        batch.drop_column("cover_json")
