"""Create the reporting tables."""
from alembic import op

from microservices.reporting import models
from microservices.reporting.database import Base

revision = "reporting_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
