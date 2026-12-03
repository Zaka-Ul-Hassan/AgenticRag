from logging.config import fileConfig
from pathlib import Path
from typing import Any

from alembic.autogenerate.api import AutogenContext
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import make_url

from alembic import context
from app.core.config import settings
from app.infrastructure.db.models.analytics_chunk import AnalyticsChunk
from app.infrastructure.db.models.analytics_document import AnalyticsDocument
from app.infrastructure.db.models.analytics_document_page import AnalyticsDocumentPage
from app.infrastructure.db.models.analytics_extracted_field import AnalyticsExtractedField
from app.infrastructure.db.models.analytics_extracted_row import AnalyticsExtractedRow
from app.infrastructure.db.models.analytics_extracted_table import AnalyticsExtractedTable
from app.infrastructure.db.models.analytics_rejected_record import AnalyticsRejectedRecord
from app.infrastructure.db.models.analytics_table_catalog import AnalyticsTableCatalog
from pgvector.sqlalchemy.vector import VECTOR

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config
Path(config.get_main_option("script_location"), "versions").mkdir(
    parents=True,
    exist_ok=True,
)
database_url = make_url(settings.DATABASE_URL)
if database_url.drivername == "postgresql+asyncpg":
    database_url = database_url.set(drivername="postgresql+psycopg")
config.set_main_option(
    "sqlalchemy.url",
    database_url.render_as_string(hide_password=False).replace("%", "%%"),
)

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_MODEL_REGISTRY = (
    AnalyticsChunk,
    AnalyticsDocument,
    AnalyticsDocumentPage,
    AnalyticsExtractedField,
    AnalyticsExtractedRow,
    AnalyticsExtractedTable,
    AnalyticsRejectedRecord,
    AnalyticsTableCatalog,
)
target_metadata = _MODEL_REGISTRY[0].metadata


def _render_item(
    type_: str,
    obj: Any,
    autogen_context: AutogenContext,
) -> bool:
    """Include the pgvector import in generated Alembic revisions."""
    if type_ == "type" and isinstance(obj, VECTOR):
        autogen_context.imports.add("import pgvector.sqlalchemy.vector")
    return False


# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_item=_render_item,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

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
            render_item=_render_item,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
