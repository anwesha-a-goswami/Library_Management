"""Create the fine tables."""
from alembic import op

from microservices.fine_management import models
from microservices.fine_management.database import Base

revision = "fine_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
