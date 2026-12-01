from microservices.reporting import models
from microservices.reporting.database import Base
from microservices.common import settings
from microservices.migration_env import run_migrations

run_migrations(Base.metadata, settings.reporting_database_url)
