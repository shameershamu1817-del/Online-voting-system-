from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models import (
    BallotSelection,
    BallotSubmission,
    Candidate,
    Election,
    ElectionPosition,
    Organization,
    User,
    VoterEligibility,
)
from app.security import password_context


@pytest.fixture
def test_session_factory():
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
        position = ElectionPosition(
            id="position-1",
            election_id="election-1",
            title="President",
            created_at=now,
        )
        candidate = Candidate(
            id="candidate-1",
            election_id="election-1",
            full_name="Test Candidate",
            position="President",
            biography="Candidate biography",
            manifesto="Candidate manifesto",
            is_approved=True,
            profile_image=None,
            created_at=now,
        )
        eligibility = VoterEligibility(
            id="eligibility-1",
            election_id="election-1",
            voter_id="voter-1",
            status="eligible",
            voter_group="test-voters",
            credential_hash=None,
            credential_consumed=False,
            created_at=now,
        )
        db.add_all([organization, user, election, position, candidate, eligibility])
        db.commit()

    yield test_session
    engine.dispose()


@pytest.fixture
def client(test_session_factory):
    def override_get_db():
        with test_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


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


def test_voters_cannot_view_results_until_election_closes(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    )
    token = login.json()["access_token"]
    response = client.get(
        "/api/elections/election-1/results",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 409


def test_closed_results_are_available_to_voters_with_turnout(client, test_session_factory):
    now = datetime.utcnow()
    with test_session_factory() as db:
        election = db.get(Election, "election-1")
        election.status = "closed"
        election.end_time = now - timedelta(minutes=1)
        db.add(
            BallotSubmission(
                id="ballot-1",
                election_id=election.id,
                voter_id="voter-1",
                ballot_reference="receipt-1",
                status="accepted",
                submitted_at=now - timedelta(minutes=5),
            )
        )
        db.add(
            BallotSelection(
                id="selection-1",
                ballot_id="ballot-1",
                position="President",
                candidate_id="candidate-1",
                created_at=now - timedelta(minutes=5),
            )
        )
        db.commit()

    login = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    )
    token = login.json()["access_token"]
    response = client.get(
        "/api/elections/election-1/results",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    results = response.json()
    assert results["total_ballots"] == 1
    assert results["eligible_voters"] == 1
    assert results["turnout_percentage"] == 100
    assert results["results"][0]["candidate_name"] == "Test Candidate"
    assert results["results"][0]["votes"] == 1


def test_voter_cannot_view_another_organizations_results(client, test_session_factory):
    now = datetime.utcnow()
    with test_session_factory() as db:
        db.add(
            Organization(
                id="org-2",
                name="Other Org",
                slug="other-org",
                created_at=now,
            )
        )
        db.add(
            Election(
                id="other-election",
                title="Other Election",
                description="Private to another organization",
                organization_id="org-2",
                election_type="general",
                status="closed",
                timezone="UTC",
                start_time=now - timedelta(days=2),
                end_time=now - timedelta(days=1),
                created_at=now - timedelta(days=2),
                updated_at=now,
            )
        )
        db.commit()

    login = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    )
    token = login.json()["access_token"]
    response = client.get(
        "/api/elections/other-election/results",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
