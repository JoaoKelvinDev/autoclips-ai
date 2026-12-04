"""post direto no TikTok (P-2B)

Revision ID: 0011_publishing_direct
Revises: 0010_publishing
Create Date: 2026-12-04 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_publishing_direct"
down_revision: str | None = "0010_publishing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.add_column(sa.Column("delivery", sa.String(10), nullable=False, server_default="auto"))
        batch.add_column(
            sa.Column("post_options_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'"))
        )
        batch.add_column(sa.Column("post_url", sa.String(300), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("scheduled_posts") as batch:
        batch.drop_column("post_url")
        batch.drop_column("post_options_json")
        batch.drop_column("delivery")
