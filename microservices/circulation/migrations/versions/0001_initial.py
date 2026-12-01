"""Create the circulation tables."""
from alembic import op

from microservices.circulation import models
from microservices.circulation.database import Base

revision = "circulation_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
