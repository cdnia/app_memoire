"""
Alembic migration environment for the academic API.

This script is invoked by every Alembic command (revision, upgrade,
downgrade, ...). It bridges Alembic with the application's source of
truth for both the metadata and the database URL:

* target_metadata is taken from app.database.Base, after importing
  app.models so that the three ORM classes (Student, Subject, Grade)
  have been registered on Base.metadata. Without that import, Alembic
  autogenerate would see an empty metadata and generate empty
  migrations.

* The database URL comes from app.config.get_settings().database_url,
  which itself is constructed from the POSTGRES_* variables in .env
  (or environment variables in production). The sqlalchemy.url field
  in alembic.ini is intentionally left blank.

Configuration knobs:

* compare_type=True activates Alembic's type comparison: future
  schema changes such as String(50) -> String(100) will be detected
  by autogenerate. Without this flag, type changes are silently
  missed and migrations have to be hand-written for them.

* compare_server_default=True does the same for server-side
  defaults such as func.now() on TIMESTAMPTZ columns. Same rationale.

* NullPool is used for the migration's engine because each migration
  is a one-shot operation; a queue pool would leave idle connections
  open after the migration completes.
"""
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# Import the application's declarative base and all model modules.
# Importing app.models triggers registration of Student, Subject and
# Grade on Base.metadata via the __init__.py re-exports.
from app.config import get_settings
from app.database import Base
import app.models  # noqa: F401  (side effect: registers ORM classes)


# Alembic Config object that wraps alembic.ini.
config = context.config

# Inject the runtime database URL, computed from the application's
# settings, into the Alembic config. This lets engine_from_config()
# below pick it up as if it had been written in alembic.ini, while
# keeping .env (and only .env) as the source of truth for credentials.
config.set_main_option("sqlalchemy.url", get_settings().database_url)

# Configure Python logging from alembic.ini if it has the relevant
# sections (the default file does).
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata object that autogenerate compares against the live database.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    Generates SQL statements to stdout instead of executing them
    against a live database. Useful when the migration must be
    handed to a DBA for review before being applied to production.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode.

    Opens a live connection to PostgreSQL and applies the migrations
    transactionally. NullPool ensures the connection is closed
    immediately when the migration completes.
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()