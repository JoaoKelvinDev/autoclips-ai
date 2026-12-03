"""render local do Studio

Revision ID: 0009_studio_render
Revises: 0008_studio
Create Date: 2026-12-02 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.core.types

revision: str = "0009_studio_render"
down_revision: str | None = "0008_studio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("animation_projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("render_status", sa.String(20), nullable=False, server_default="idle"))
        batch_op.add_column(sa.Column("render_progress", sa.Float(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("render_message", sa.String(200), nullable=True))
        batch_op.add_column(sa.Column("render_error", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("render_cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("render_settings_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'"))
        )
        batch_op.add_column(sa.Column("video_storage_key", sa.String(500), nullable=True))
        batch_op.add_column(sa.Column("video_duration_seconds", sa.Float(), nullable=True))
        batch_op.add_column(
            sa.Column("rendered_at", app.core.types.UTCDateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("animation_projects", schema=None) as batch_op:
        for col in (
            "rendered_at",
            "video_duration_seconds",
            "video_storage_key",
            "render_settings_json",
            "render_cancel_requested",
            "render_error",
            "render_message",
            "render_progress",
            "render_status",
        ):
            batch_op.drop_column(col)
