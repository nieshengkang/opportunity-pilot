"""Enable pgvector for this database before adding business tables."""

from alembic import op

revision = "0001_enable_vector"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # A pre-existing extension can be shared. Never drop it on a revision rollback.
    pass
