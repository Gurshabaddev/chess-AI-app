from alembic import context
from sqlalchemy import create_engine

from backend.db import Base, database_url


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if "connection" in context.config.attributes:
    migrate(context.config.attributes["connection"])
else:
    with create_engine(database_url()).begin() as connection:
        migrate(connection)
