from alembic import context
from sqlalchemy import create_engine

from database import url

engine = create_engine(
    "postgresql+psycopg://" + url().split("://", 1)[1],
    connect_args={"connect_timeout": 5},
)
with engine.begin() as conn:
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()
