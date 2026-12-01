"""Create the catalogue tables."""
from alembic import op

from microservices.catalogue import models
from microservices.catalogue.database import Base

revision = "catalogue_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
