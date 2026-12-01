from microservices.catalogue import models
from microservices.catalogue.database import Base
from microservices.common import settings
from microservices.migration_env import run_migrations

run_migrations(Base.metadata, settings.catalogue_database_url)
