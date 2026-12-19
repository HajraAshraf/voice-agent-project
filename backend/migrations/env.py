from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.config import settings

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

# Set this to the models' metadata once tables exist, so Alembic can compare
# the models with the database and write migrations from the difference.
target_metadata = None


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (alembic upgrade head --sql)."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(settings.database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
