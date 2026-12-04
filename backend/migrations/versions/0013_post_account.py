"""conta do TikTok de cada post (Fase P-3A: várias contas)

Revision ID: 0013_post_account
Revises: 0012_clip_covers
Create Date: 2026-12-04 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_post_account"
down_revision: str | None = "0012_clip_covers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.add_column(sa.Column("account_id", sa.String(100), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.drop_column("account_id")
