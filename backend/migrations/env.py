from alembic import context

from app.core import models as core_models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, build_engine
from app.entertainment import models as entertainment_models  # noqa: F401
from app.habits import models as habit_models  # noqa: F401
from app.news import models as news_models  # noqa: F401
from app.profile import models  # noqa: F401
from app.recommendations import models as recommendation_models  # noqa: F401

# Import feature models here when they are introduced, so autogenerate sees them.
target_metadata = Base.metadata
engine = build_engine(get_settings().database_url)

if context.is_offline_mode():
    context.configure(
        url=engine.url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
