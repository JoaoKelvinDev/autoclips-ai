"""vídeos do Studio IA na agenda de publicação

Revision ID: 0014_studio_posts
Revises: 0013_post_account
Create Date: 2026-12-10 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_studio_posts"
down_revision: str | None = "0013_post_account"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.alter_column("clip_id", existing_type=sa.String(36), nullable=True)
        batch.alter_column("project_id", existing_type=sa.String(36), nullable=True)
        batch.add_column(sa.Column("animation_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "fk_scheduled_posts_animation_id",
            "animation_projects",
            ["animation_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("ix_scheduled_posts_animation_id", ["animation_id"])


def downgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.drop_index("ix_scheduled_posts_animation_id")
        batch.drop_constraint("fk_scheduled_posts_animation_id", type_="foreignkey")
        batch.drop_column("animation_id")
        batch.alter_column("project_id", existing_type=sa.String(36), nullable=False)
        batch.alter_column("clip_id", existing_type=sa.String(36), nullable=False)
