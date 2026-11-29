from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .db import Base, engine, SessionLocal
from .models import (
    BallotSelection,
    BallotSubmission,
    Candidate,
    Election,
    ElectionPosition,
    Organization,
    User,
    VoterEligibility,
)
from .security import password_context


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    now = utc_now()
    with SessionLocal() as db:
        org = db.query(Organization).filter_by(slug="demo-university").first()
        if org is None:
            org = Organization(
                id=str(uuid4()),
                name="Demo University",
                slug="demo-university",
                description="Fictional organization for development demonstrations.",
                created_at=now,
            )
            db.add(org)
            db.flush()

        accounts = [
            ("Super Administrator", "admin@votex-demo.com", "super_admin"),
            ("Election Officer", "officer@votex-demo.com", "election_officer"),
            ("Demo Candidate", "candidate@votex-demo.com", "candidate"),
        ]
        for name, email, role in accounts:
            if db.query(User).filter_by(email=email).first() is None:
                db.add(User(
                    id=str(uuid4()),
                    full_name=name,
                    email=email,
                    mobile="0000000000",
                    password_hash=password_context.hash("DemoOnly!2026"),
                    role=role,
                    organization_id=org.id,
                    is_active=True,
                    email_verified=True,
                    created_at=now,
                ))

        for index in range(1, 21):
            email = f"voter{index:02d}@votex-demo.com"
            if db.query(User).filter_by(email=email).first() is None:
                db.add(User(
                    id=str(uuid4()),
                    full_name=f"Fictional Voter {index:02d}",
                    email=email,
                    mobile=f"555000{index:04d}",
                    password_hash=password_context.hash("DemoOnly!2026"),
                    role="voter",
                    organization_id=org.id,
                    is_active=True,
                    email_verified=True,
                    created_at=now,
                ))

        if db.query(Election).filter_by(title="Student Council Election").first() is None:
            election = Election(
                id=str(uuid4()),
                title="Student Council Election",
                description="Demonstration election for fictional student council positions.",
                organization_id=org.id,
                election_type="student_council",
                status="active",
                timezone="UTC",
                start_time=now - timedelta(hours=1),
                end_time=now + timedelta(days=7),
                created_at=now,
                updated_at=now,
            )
            db.add(election)
            db.flush()
            position = ElectionPosition(
                id=str(uuid4()),
                election_id=election.id,
                title="President",
                created_at=now,
            )
            db.add(position)
            for name in ("Asha Verma", "Mateo Rivera", "Priya Shah"):
                db.add(Candidate(
                    id=str(uuid4()),
                    election_id=election.id,
                    full_name=name,
                    position="President",
                    biography="Fictional candidate profile for demonstration purposes.",
                    manifesto="Committed to transparent and inclusive student representation.",
                    is_approved=True,
                    created_at=now,
                ))
        else:
            election = db.query(Election).filter_by(title="Student Council Election").first()

        if election is not None:
            voter_users = db.query(User).filter_by(
                role="voter",
                organization_id=org.id,
            ).all()
            for voter in voter_users:
                exists = db.query(VoterEligibility).filter_by(
                    election_id=election.id,
                    voter_id=voter.id,
                ).first()
                if exists is None:
                    db.add(VoterEligibility(
                        id=str(uuid4()),
                        election_id=election.id,
                        voter_id=voter.id,
                        status="eligible",
                        voter_group="all-voters",
                        credential_consumed=False,
                        created_at=now,
                    ))

        completed_election = db.query(Election).filter_by(
            title="Completed Student Council Election"
        ).first()
        if completed_election is None:
            completed_start = now - timedelta(days=30)
            completed_end = now - timedelta(days=23)
            completed_election = Election(
                id=str(uuid4()),
                title="Completed Student Council Election",
                description="Fictional completed election with sample results.",
                organization_id=org.id,
                election_type="student_council",
                status="closed",
                timezone="UTC",
                start_time=completed_start,
                end_time=completed_end,
                created_at=completed_start,
                updated_at=completed_end,
            )
            db.add(completed_election)
            db.flush()
            db.add(ElectionPosition(
                id=str(uuid4()),
                election_id=completed_election.id,
                title="President",
                created_at=completed_start,
            ))
            candidate_ids = []
            candidates = [
                ("Asha Verma", "Committed to transparent student representation."),
                ("Mateo Rivera", "Focused on student wellbeing and campus activities."),
                ("Priya Shah", "Promoting inclusive events and student support."),
            ]
            for name, manifesto in candidates:
                candidate_id = str(uuid4())
                candidate_ids.append(candidate_id)
                db.add(Candidate(
                    id=candidate_id,
                    election_id=completed_election.id,
                    full_name=name,
                    position="President",
                    biography="Fictional candidate profile for demonstration purposes.",
                    manifesto=manifesto,
                    is_approved=True,
                    profile_image=None,
                    created_at=completed_start,
                ))

            for voter in voter_users:
                db.add(VoterEligibility(
                    id=str(uuid4()),
                    election_id=completed_election.id,
                    voter_id=voter.id,
                    status="eligible",
                    voter_group="all-voters",
                    credential_consumed=False,
                    created_at=completed_start,
                ))

            for index, voter in enumerate(voter_users[:12]):
                candidate_index = 0 if index < 5 else 1 if index < 9 else 2
                ballot_id = str(uuid4())
                db.add(BallotSubmission(
                    id=ballot_id,
                    election_id=completed_election.id,
                    voter_id=voter.id,
                    ballot_reference=f"DEMO-CLOSED-{index + 1:02d}",
                    status="accepted",
                    submitted_at=completed_end,
                ))
                db.add(BallotSelection(
                    id=str(uuid4()),
                    ballot_id=ballot_id,
                    position="President",
                    candidate_id=candidate_ids[candidate_index],
                    created_at=completed_end,
                ))

        db.commit()
    print("Development demo data seeded.")


if __name__ == "__main__":
    seed()
