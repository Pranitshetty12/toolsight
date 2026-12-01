from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine

from secondlook.db.models import Base

url = context.config.get_main_option("sqlalchemy.url") or os.environ["SECONDLOOK_DB"]

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
