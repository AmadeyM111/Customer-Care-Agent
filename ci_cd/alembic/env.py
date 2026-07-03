import sys
import os

#src_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'src')
#sys.path.insert(0, src_path)

from sqlalchemy import pool, create_engine, text
from sqlalchemy.engine import URL

from alembic import context
from logging.config import fileConfig

from infrastructure.postgress_driver.models.sql_alchemy_models import (
    Log, Task,
    Base,
)


from config.config import settings

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    user = settings.get("ALEMBIC_POSTGRES_USER", "")
    password = settings.get("ALEMBIC_POSTGRES_PASSWORD", "")

    if not user or not password:
        user = settings.get("POSTGRES_USER")
        password = settings.get("POSTGRES_PASSWORD")

    url = URL.create(
        drivername="postgresql+psycopg2",
        username=user,
        password=password,
        host=settings("POSTGRES_HOST"),
        port=settings("POSTGRES_PORT"),
        database=settings("POSTGRES_DB"),
        query={
            "sslmode": "verify-full",
            "target_session_attrs": "read-write",
            "options": f"-csearch_path={settings["POSTGRES_SCHEMA"]}",
        },
    )

    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={"sslmode": "allow"},
    )

    with connectable.connect() as connection:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {settings.get('POSTGRES_SCHEMA', 'public')}"))
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()



run_migrations_online()
