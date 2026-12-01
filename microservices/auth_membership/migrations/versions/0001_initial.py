"""Create the auth and membership tables."""
from alembic import op

from microservices.auth_membership import models
from microservices.auth_membership.database import Base

revision = "auth_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
