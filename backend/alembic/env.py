from alembic import context

from backend.app.config import setting
from backend.app.db import engine
from backend.app.models import Base

if context.is_offline_mode():
    context.configure(url=setting("DATABASE_URL"), target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
