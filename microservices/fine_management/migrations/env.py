from microservices.fine_management import models
from microservices.fine_management.database import Base
from microservices.common import settings
from microservices.migration_env import run_migrations

run_migrations(Base.metadata, settings.fine_database_url)
