"""link de vídeo no Studio (H-2): estado próprio da análise e render_error de volta

A revisão 3c8be3242c7e (rascunho da H-2) trocou render_error por colunas que o resto do código
não usa e guardava o progresso do link no estado do render. Esta revisão desfaz isso e cria o
estado separado da análise do link.

Revision ID: 0015_video_link
Revises: 3c8be3242c7e
Create Date: 2026-12-18 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.core.types

revision: str = "0015_video_link"
down_revision: str | None = "3c8be3242c7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("animation_projects") as batch:
        batch.add_column(sa.Column("render_error", sa.Text(), nullable=True))
        batch.add_column(sa.Column("link_status", sa.String(20), nullable=False, server_default="idle"))
        batch.add_column(sa.Column("link_progress", sa.Float(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("link_message", sa.String(200), nullable=True))
        batch.add_column(sa.Column("link_error", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column("link_cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.execute("UPDATE animation_projects SET render_error = render_error_message")
    with op.batch_alter_table("animation_projects") as batch:
        batch.drop_column("render_stage")
        batch.drop_column("render_error_code")
        batch.drop_column("render_error_message")
        batch.drop_column("render_started_at")
        batch.drop_column("render_finished_at")


def downgrade() -> None:
    with op.batch_alter_table("animation_projects") as batch:
        batch.add_column(sa.Column("render_stage", sa.String(30), nullable=True))
        batch.add_column(sa.Column("render_error_code", sa.String(40), nullable=True))
        batch.add_column(sa.Column("render_error_message", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column("render_started_at", app.core.types.UTCDateTime(timezone=True), nullable=True)
        )
        batch.add_column(
            sa.Column("render_finished_at", app.core.types.UTCDateTime(timezone=True), nullable=True)
        )
    op.execute("UPDATE animation_projects SET render_error_message = render_error")
    with op.batch_alter_table("animation_projects") as batch:
        batch.drop_column("link_cancel_requested")
        batch.drop_column("link_error")
        batch.drop_column("link_message")
        batch.drop_column("link_progress")
        batch.drop_column("link_status")
        batch.drop_column("render_error")
