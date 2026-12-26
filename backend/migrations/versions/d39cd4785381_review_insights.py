"""Store post-game suggestions and adaptive decisions on the exact played ply."""

import sqlalchemy as sa
from alembic import op

revision = "d39cd4785381"
down_revision = "bb1bf1faed43"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("chess_moves", sa.Column("insight", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("chess_moves") as table:
        table.drop_column("insight")
