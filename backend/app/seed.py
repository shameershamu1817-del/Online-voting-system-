from datetime import datetime, timezone
from uuid import uuid4

from .db import Base, engine, SessionLocal
from .migrate import apply_migrations
from .models import Organization, User
from .security import password_context


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    apply_migrations()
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
        db.commit()
    print("Development organization and administrator accounts seeded.")


if __name__ == "__main__":
    seed()
