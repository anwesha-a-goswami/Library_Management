import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt

os.environ["SECRET_KEY"] = "tests-only-secret-key-that-is-at-least-32-characters"
os.environ["INTERNAL_SERVICE_KEY"] = "tests-only-internal-key-that-is-at-least-32-characters"

from microservices.common import settings


@pytest.fixture(scope="session")
def test_databases():
    test_database_settings = {
        "AUTH": settings.test_auth_database_url,
        "CATALOGUE": settings.test_catalogue_database_url,
        "CIRCULATION": settings.test_circulation_database_url,
        "FINE": settings.test_fine_database_url,
        "REPORTING": settings.test_reporting_database_url,
    }
    for service, url in test_database_settings.items():
        if not url or not url.startswith("postgresql+psycopg://"):
            pytest.skip(
                f"Set TEST_{service}_DATABASE_URL to a dedicated PostgreSQL test database"
            )
        os.environ[f"{service}_DATABASE_URL"] = url

    from microservices.auth_membership.database import Base as AuthBase, engine as auth_engine
    from microservices.catalogue.database import Base as CatalogueBase, engine as catalogue_engine
    from microservices.circulation.database import Base as CirculationBase, engine as circulation_engine
    from microservices.fine_management.database import Base as FineBase, engine as fine_engine
    from microservices.reporting.database import Base as ReportingBase, engine as reporting_engine

    databases = (
        (AuthBase, auth_engine),
        (CatalogueBase, catalogue_engine),
        (CirculationBase, circulation_engine),
        (FineBase, fine_engine),
        (ReportingBase, reporting_engine),
    )
    for base, engine in databases:
        base.metadata.drop_all(bind=engine)
        base.metadata.create_all(bind=engine)
    yield
    for base, engine in databases:
        base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(scope="module")
def auth_client(test_databases):
    from microservices.auth_membership.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def catalogue_client(test_databases):
    from microservices.catalogue.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def circulation_client(test_databases):
    from microservices.circulation.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def fine_client(test_databases):
    from microservices.fine_management.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def reporting_client(test_databases):
    from microservices.reporting.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def access_token():
    def create_token(role: str, user_id=None) -> str:
        return jwt.encode({
            "sub": str(user_id or uuid4()),
            "role": role,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }, settings.secret_key, algorithm="HS256")

    return create_token