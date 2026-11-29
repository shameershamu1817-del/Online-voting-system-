from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    mobile: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(50))
    organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean)
    email_verified: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Election(Base):
    __tablename__ = "elections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    election_type: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50))
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    timezone: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class ElectionPosition(Base):
    __tablename__ = "election_positions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"))
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        Index("uq_candidates_election_symbol", "election_id", "symbol", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"))
    full_name: Mapped[str] = mapped_column(String(200))
    position: Mapped[str] = mapped_column(String(200))
    biography: Mapped[str] = mapped_column(Text)
    manifesto: Mapped[str] = mapped_column(Text)
    is_approved: Mapped[bool] = mapped_column(Boolean)
    profile_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    profile_image_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    profile_image_mime_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    symbol: Mapped[str | None] = mapped_column(String(80), nullable=True)
    symbol_image_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    symbol_image_mime_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    class_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class BallotSubmission(Base):
    __tablename__ = "ballot_submissions"
    __table_args__ = (
        Index(
            "uq_ballot_submissions_voter_election",
            "election_id",
            "voter_id",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"))
    voter_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    ballot_reference: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(50))
    submitted_at: Mapped[datetime] = mapped_column(DateTime)


class BallotSelection(Base):
    __tablename__ = "ballot_selections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ballot_id: Mapped[str] = mapped_column(ForeignKey("ballot_submissions.id"))
    position: Mapped[str] = mapped_column(String(200))
    candidate_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(200))
    details: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class VoterEligibility(Base):
    __tablename__ = "voter_eligibility"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"))
    voter_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(50))
    voter_group: Mapped[str | None] = mapped_column(String(100), nullable=True)
    credential_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    credential_consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)
