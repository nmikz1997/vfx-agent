from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""CREATE TABLE graph_versions(name text,revision int CHECK(revision>0),
    graph jsonb NOT NULL,compiled jsonb NOT NULL,created_at timestamptz DEFAULT now(),PRIMARY KEY(name,revision))""")


def downgrade():
    raise RuntimeError("Restore verified backup")
