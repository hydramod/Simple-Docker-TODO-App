# alembic/env.py
import os, sys
from pathlib import Path
from alembic import context
from sqlalchemy import create_engine


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models import target_metadata

url = os.getenv("DATABASE_URL") or context.config.get_main_option("sqlalchemy.url")

def run_migrations_offline():
    context.configure(url=url, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    connectable = create_engine(url, pool_pre_ping=True)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
