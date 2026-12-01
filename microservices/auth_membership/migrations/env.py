from microservices.auth_membership import models
from microservices.auth_membership.database import Base
from microservices.common import settings
from microservices.migration_env import run_migrations

run_migrations(Base.metadata, settings.auth_database_url)
