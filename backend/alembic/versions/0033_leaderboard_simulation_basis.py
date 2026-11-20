"""Verify the private UE inputs used by a published leaderboard score."""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leaderboard_profiles", sa.Column("published_simulation_basis_digest", sa.String(64)))


def downgrade() -> None:
    op.drop_column("leaderboard_profiles", "published_simulation_basis_digest")
