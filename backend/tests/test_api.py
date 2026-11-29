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
        officer = User(
            id="officer-1",
            full_name="Test Officer",
            email="officer@example.com",
            mobile="0000000001",
            password_hash=password_context.hash("test-password"),
            role="election_officer",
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
            symbol="🌟 Star",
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
        db.add_all([organization, user, officer, election, position, candidate, eligibility])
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


def test_voters_cannot_view_results_before_publication(client):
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


def test_closed_results_are_hidden_until_officially_published(client, test_session_factory):
    with test_session_factory() as db:
        db.get(Election, "election-1").status = "closed"
        db.commit()
    token = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    ).json()["access_token"]
    response = client.get(
        "/api/elections/election-1/results",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 409


def test_closed_results_are_available_to_voters_with_turnout(client, test_session_factory):
    now = datetime.utcnow()
    with test_session_factory() as db:
        election = db.get(Election, "election-1")
        election.status = "published"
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
    assert results["results"][0]["symbol"] == "🌟 Star"


def test_officer_can_manage_candidates_and_symbols_are_unique(client, test_session_factory):
    with test_session_factory() as db:
        db.get(Election, "election-1").status = "draft"
        db.commit()
    token = client.post(
        "/api/auth/login",
        json={"email": "officer@example.com", "password": "test-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "full_name": "Candidate Two",
        "position": "President",
        "symbol": "🦁 Lion",
        "department": "Science",
        "class_name": "Year 2",
    }
    created = client.post(
        "/api/elections/election-1/candidates",
        json=payload,
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["symbol"] == "🦁 Lion"
    assert created.json()["department"] == "Science"

    duplicate = client.post(
        "/api/elections/election-1/candidates",
        json={**payload, "full_name": "Candidate Three"},
        headers=headers,
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/elections/election-1/candidates/{created.json()['id']}",
        json={"full_name": "Updated Candidate", "symbol": "🚲 Bicycle"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Updated Candidate"
    assert updated.json()["symbol"] == "🚲 Bicycle"

    deleted = client.delete(
        f"/api/elections/election-1/candidates/{created.json()['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204


def test_candidate_photo_upload_validation_and_scoped_display(client, test_session_factory):
    with test_session_factory() as db:
        db.get(Election, "election-1").status = "draft"
        db.commit()
    token = client.post(
        "/api/auth/login",
        json={"email": "officer@example.com", "password": "test-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/elections/election-1/candidates",
        json={
            "full_name": "Photo Candidate",
            "position": "President",
            "symbol": "🪷 Lotus",
        },
        headers=headers,
    )
    candidate_id = created.json()["id"]
    invalid = client.post(
        f"/api/elections/election-1/candidates/{candidate_id}/photo",
        files={"file": ("not-image.txt", b"not an image", "text/plain")},
        headers=headers,
    )
    assert invalid.status_code == 415
    invalid_signature = client.post(
        f"/api/elections/election-1/candidates/{candidate_id}/photo",
        files={"file": ("not-image.png", b"not a PNG", "image/png")},
        headers=headers,
    )
    assert invalid_signature.status_code == 415

    image_bytes = bytes.fromhex(
        "89504e470d0a1a0a0000000d494844520000000100000001"
        "08060000001f15c4890000000b49444154789c636000020000"
        "050001a5f645400000000049454e44ae426082"
    )
    uploaded = client.post(
        f"/api/elections/election-1/candidates/{candidate_id}/photo",
        files={"file": ("portrait.png", image_bytes, "image/png")},
        headers=headers,
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["profile_image"].endswith(f"/{candidate_id}/photo")
    symbol_uploaded = client.post(
        f"/api/elections/election-1/candidates/{candidate_id}/symbol-image",
        files={"file": ("symbol.png", image_bytes, "image/png")},
        headers=headers,
    )
    assert symbol_uploaded.status_code == 200
    assert symbol_uploaded.json()["symbol_image"].endswith(
        f"/{candidate_id}/symbol-image"
    )

    approved = client.post(
        f"/api/elections/election-1/candidates/{candidate_id}/approval",
        headers=headers,
    )
    assert approved.status_code == 200
    voter_token = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    ).json()["access_token"]
    voters = client.get(
        "/api/elections/election-1/candidates",
        headers={"Authorization": f"Bearer {voter_token}"},
    )
    assert voters.status_code == 200
    photo_url = next(
        candidate["profile_image"]
        for candidate in voters.json()
        if candidate["id"] == candidate_id
    )
    displayed = client.get(photo_url, headers=headers)
    assert displayed.status_code == 200
    assert displayed.content == image_bytes


def test_demo_elections_are_hidden_without_deleting_their_records(client, test_session_factory):
    with test_session_factory() as db:
        db.get(Election, "election-1").is_demo = True
        db.commit()
    token = client.post(
        "/api/auth/login",
        json={"email": "voter@example.com", "password": "test-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/elections", headers=headers).json() == []
    assert client.get(
        "/api/elections/election-1/candidates",
        headers=headers,
    ).status_code == 404
    with test_session_factory() as db:
        assert db.get(Candidate, "candidate-1") is not None


def test_candidate_with_recorded_votes_cannot_be_deleted(client, test_session_factory):
    with test_session_factory() as db:
        election = db.get(Election, "election-1")
        election.status = "draft"
        db.add(
            BallotSubmission(
                id="ballot-keep",
                election_id=election.id,
                voter_id="voter-1",
                ballot_reference="receipt-keep",
                status="accepted",
                submitted_at=datetime.utcnow(),
            )
        )
        db.add(
            BallotSelection(
                id="selection-keep",
                ballot_id="ballot-keep",
                position="President",
                candidate_id="candidate-1",
                created_at=datetime.utcnow(),
            )
        )
        db.commit()
    token = client.post(
        "/api/auth/login",
        json={"email": "officer@example.com", "password": "test-password"},
    ).json()["access_token"]
    response = client.delete(
        "/api/elections/election-1/candidates/candidate-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 409
    with test_session_factory() as db:
        assert db.get(Candidate, "candidate-1") is not None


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
