"""Alembic setup. Uses the database from .env, or the one given by code
(the tests pass the test database through `config.attributes["engine"]`)."""
from alembic import context

from app.core.database import make_engine
from app.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = config.attributes.get("engine") or make_engine()
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline mode is not used in this project.")
run_migrations_online()
