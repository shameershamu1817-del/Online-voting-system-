from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models import Election, Organization, User
from app.security import password_context


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    with test_session() as db:
        now = datetime.utcnow()
        organization = Organization(
            id="org-1", name="Test Org", slug="test-org", created_at=now
        )
        user = User(
            id="voter-1",
            full_name="Test Voter",
            email="voter@example.com",
            mobile="0000000000",
            password_hash=password_context.hash("test-password"),
            role="voter",
            organization_id="org-1",
            is_active=True,
            email_verified=True,
            created_at=now,
        )
        election = Election(
            id="election-1",
            title="Test Election",
            description="A test election",
            organization_id="org-1",
            election_type="general",
            status="active",
            timezone="UTC",
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=1),
            created_at=now,
            updated_at=now,
        )
        db.add_all([organization, user, election])
        db.commit()

    def override_get_db():
        with test_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_login_and_list_elections(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]

    elections = client.get(
        "/api/elections", headers={"Authorization": f"Bearer {token}"}
    )
    assert elections.status_code == 200
    assert elections.json()[0]["id"] == "election-1"
    assert elections.json()[0]["has_voted"] is False


def test_login_rejects_invalid_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_registration_and_duplicate_rejection(client):
    payload = {
        "full_name": "New Voter",
        "email": "new-voter@example.com",
        "mobile": "5551234567",
        "password": "safe-password",
        "organization_slug": "test-org",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    duplicate = client.post("/api/auth/register", json=payload)
    assert duplicate.status_code == 409
