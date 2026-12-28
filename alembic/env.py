from logging.config import fileConfig

from alembic import context

import app.models  # noqa: F401  registers the tables on Base.metadata
from app.database import Base, engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

# Uses the app's own engine, so the database URL is configured in one place
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
