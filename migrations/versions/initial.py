from alembic import op
from sqlalchemy import inspect

revision = "0001"
down_revision = None


def upgrade():
    db = op.get_bind()
    i = inspect(db)
    table = "vfx_effect_versions"
    if i.has_table(table):
        cols = {c["name"]: str(c["type"]) for c in i.get_columns(table)}
        if cols != {
            "name": "TEXT",
            "revision": "INTEGER",
            "created_at": "TIMESTAMP",
            "config": "JSONB",
        } or i.get_pk_constraint(table)["constrained_columns"] != ["name", "revision"]:
            raise RuntimeError("Unexpected legacy preset schema. No changes applied.")
        from schema import resolve

        for name, config in db.exec_driver_sql(
            "SELECT name,config FROM vfx_effect_versions"
        ):
            if resolve(config).name != name:
                raise ValueError("Preset name mismatch")
    else:
        op.execute(
            "CREATE TABLE vfx_effect_versions(name text,revision int CHECK(revision>0),config jsonb NOT NULL,created_at timestamp DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(name,revision))"
        )
    op.execute("""CREATE TABLE projects(
    id uuid PRIMARY KEY,name text NOT NULL,description text NOT NULL DEFAULT '',lock_version bigint NOT NULL DEFAULT 1,
    head_revision int,published_revision int,created_at timestamptz DEFAULT now(),updated_at timestamptz DEFAULT now(),archived_at timestamptz)""")
    op.execute("CREATE INDEX projects_cursor ON projects(updated_at DESC,id DESC)")
    op.execute("""CREATE TABLE project_versions(project_id uuid REFERENCES projects,revision integer CHECK(revision>0),parent_revision integer,manifest jsonb NOT NULL,created_at timestamptz DEFAULT now(),
    PRIMARY KEY(project_id,revision),FOREIGN KEY(project_id,parent_revision) REFERENCES project_versions, CHECK(parent_revision<revision))""")
    op.execute(
        "ALTER TABLE projects ADD FOREIGN KEY(id,head_revision) REFERENCES project_versions,ADD FOREIGN KEY(id,published_revision) REFERENCES project_versions"
    )
    op.execute("CREATE TABLE assets(sha256 text PRIMARY KEY,bytes bigint NOT NULL)")
    op.execute(
        "CREATE TABLE project_assets(project_id uuid REFERENCES projects,sha256 text REFERENCES assets,filename text,PRIMARY KEY(project_id,sha256,filename))"
    )
    op.execute(
        "CREATE TABLE publications(project_id uuid,revision int,created_at timestamptz DEFAULT now(),FOREIGN KEY(project_id,revision) REFERENCES project_versions)"
    )
    op.execute(
        """CREATE TABLE render_jobs(id uuid PRIMARY KEY,project_id uuid,revision int,status text NOT NULL,profile text,created_at timestamptz DEFAULT now(),result jsonb,FOREIGN KEY(project_id,revision) REFERENCES project_versions)"""
    )


def downgrade():
    raise RuntimeError("Restore verified backup instead of dropping project data")
