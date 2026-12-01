from microservices.circulation import models
from microservices.circulation.database import Base
from microservices.common import settings
from microservices.migration_env import run_migrations

run_migrations(Base.metadata, settings.circulation_database_url)
