from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("""CREATE TABLE render_outputs(job_id uuid PRIMARY KEY REFERENCES render_jobs,asset_id uuid UNIQUE NOT NULL,profile text NOT NULL,
    checksum text NOT NULL,filename text NOT NULL,duration_us bigint NOT NULL CHECK(duration_us>0))""")


def downgrade():
    raise RuntimeError("Restore verified backup")
