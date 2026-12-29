from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.database import Base
from app.models import tables  # noqa: F401  (registers the tables)


def run_migrations() -> None:
    engine = create_engine(settings.database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()