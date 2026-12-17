from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""ALTER TABLE render_jobs ADD COLUMN request jsonb, ADD COLUMN heartbeat timestamptz,
    ADD COLUMN cancel_requested boolean NOT NULL DEFAULT false, ADD COLUMN finished_at timestamptz""")
    op.execute(
        "CREATE INDEX pending_render ON render_jobs(created_at) WHERE status='queued'"
    )
    op.execute("""CREATE TABLE review_sessions(project_id uuid REFERENCES projects, revision int,
    rounds int DEFAULT 0, frames int DEFAULT 0, PRIMARY KEY(project_id,revision),
    FOREIGN KEY(project_id,revision) REFERENCES project_versions)""")


def downgrade():
    raise RuntimeError("Restore verified backup")
