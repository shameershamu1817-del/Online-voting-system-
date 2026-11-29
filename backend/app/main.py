import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from .db import Base, engine, get_db
from .migrate import apply_migrations
from .models import (
    AuditLog,
    BallotSelection,
    BallotSubmission,
    Candidate,
    Election,
    ElectionPosition,
    Notification,
    Organization,
    User,
    VoterEligibility,
)
from .schemas import (
    BallotReceipt,
    BallotRequest,
    CandidateCreate,
    CandidateResponse,
    CandidateUpdate,
    ElectionCreate,
    ElectionLifecycle,
    ElectionResponse,
    ElectionResults,
    LoginRequest,
    OrganizationCreate,
    RegistrationRequest,
    PasswordResetRequest,
    ResultCandidate,
    TokenResponse,
    UserResponse,
    UserStatusUpdate,
)
from .security import create_access_token, decode_access_token, password_context, verify_password

app = FastAPI(title="Votex Online Voting API", version="1.0.0")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
MAX_CANDIDATE_IMAGE_BYTES = 2 * 1024 * 1024
ALLOWED_IMAGE_SIGNATURES = {
    "image/jpeg": lambda image: image.startswith(b"\xff\xd8\xff"),
    "image/png": lambda image: image.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/webp": lambda image: (
        len(image) >= 12 and image.startswith(b"RIFF") and image[8:12] == b"WEBP"
    ),
}


class EligibilityRequest(BaseModel):
    voter_id: str
    status: str = Field(default="eligible")
    voter_group: str | None = None


async def read_candidate_image(image: UploadFile) -> tuple[bytes, str]:
    mime_type = image.content_type or ""
    signature_check = ALLOWED_IMAGE_SIGNATURES.get(mime_type)
    if signature_check is None:
        raise HTTPException(
            status_code=415,
            detail="Use a JPEG, PNG, or WebP image.",
        )
    content = await image.read(MAX_CANDIDATE_IMAGE_BYTES + 1)
    await image.close()
    if not content:
        raise HTTPException(status_code=422, detail="The selected image is empty.")
    if len(content) > MAX_CANDIDATE_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Candidate images must be 2 MB or smaller.",
        )
    if not signature_check(content):
        raise HTTPException(
            status_code=415,
            detail="The image contents do not match the selected file type.",
        )
    return content, mime_type


def candidate_image_url(candidate: Candidate, asset: str) -> str | None:
    if asset == "photo":
        if candidate.profile_image_data:
            return (
                f"/api/elections/{candidate.election_id}/candidates/"
                f"{candidate.id}/photo"
            )
        return candidate.profile_image
    if candidate.symbol_image_data:
        return (
            f"/api/elections/{candidate.election_id}/candidates/"
            f"{candidate.id}/symbol-image"
        )
    return None


def candidate_response(candidate: Candidate) -> CandidateResponse:
    return CandidateResponse(
        id=candidate.id,
        full_name=candidate.full_name,
        position=candidate.position,
        biography=candidate.biography,
        manifesto=candidate.manifesto,
        profile_image=candidate_image_url(candidate, "photo"),
        symbol=candidate.symbol,
        symbol_image=candidate_image_url(candidate, "symbol"),
        department=candidate.department,
        class_name=candidate.class_name,
        is_approved=candidate.is_approved,
    )


def require_editable_election(election: Election) -> None:
    if election.is_demo:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.status not in {"draft", "review", "scheduled"}:
        raise HTTPException(
            status_code=409,
            detail="Candidate details cannot be changed after voting starts.",
        )


def ensure_symbol_available(
    db: Session, election_id: str, symbol: str | None, exclude_candidate_id: str | None = None
) -> str | None:
    normalized_symbol = symbol.strip() if symbol else None
    if not normalized_symbol:
        return None
    query = select(Candidate.id).where(
        Candidate.election_id == election_id,
        func.lower(Candidate.symbol) == normalized_symbol.lower(),
    )
    if exclude_candidate_id is not None:
        query = query.where(Candidate.id != exclude_candidate_id)
    if db.scalar(query) is not None:
        raise HTTPException(
            status_code=409,
            detail="That symbol is already assigned to another candidate in this election.",
        )
    return normalized_symbol


@app.on_event("startup")
def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    apply_migrations()


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_election_officer(user: User) -> None:
    if user.role not in {"election_officer", "super_admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Election officer access is required",
        )


def can_access_election(user: User, election: Election) -> bool:
    return user.role == "super_admin" or user.organization_id == election.organization_id


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.id))


@app.post("/api/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegistrationRequest, db: Session = Depends(get_db)) -> UserResponse:
    organization = db.scalar(
        select(Organization).where(func.lower(Organization.slug) == payload.organization_slug.lower())
    )
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization membership identifier not found")
    existing = db.scalar(select(User.id).where(func.lower(User.email) == payload.email.lower()))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account already exists for this email")
    now = utc_now_naive()
    user = User(
        id=str(uuid4()),
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        mobile=payload.mobile,
        password_hash=password_context.hash(payload.password),
        role="voter",
        organization_id=organization.id,
        is_active=True,
        email_verified=False,
        created_at=now,
    )
    db.add(user)
    db.add(AuditLog(
        id=str(uuid4()),
        actor_id=user.id,
        action="voter_registered",
        details=json.dumps({"organization_id": organization.id}),
        created_at=now,
    ))
    db.commit()
    db.refresh(user)
    return UserResponse(id=user.id, full_name=user.full_name, email=user.email, role=user.role)


@app.get("/api/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        organization_id=user.organization_id,
    )


def require_super_admin(user: User) -> None:
    if user.role != "super_admin":
        raise HTTPException(status_code=403, detail="Super administrator access is required")


@app.get("/api/admin/stats")
def admin_stats(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, int]:
    require_super_admin(user)
    return {
        "organizations": db.scalar(select(func.count(Organization.id))) or 0,
        "users": db.scalar(select(func.count(User.id))) or 0,
        "active_elections": db.scalar(
            select(func.count(Election.id)).where(
                Election.status == "active", Election.is_demo.is_(False)
            )
        ) or 0,
        "completed_elections": db.scalar(
            select(func.count(Election.id)).where(
                Election.status.in_(("closed", "published", "archived")),
                Election.is_demo.is_(False),
            )
        ) or 0,
        "eligible_voters": db.scalar(
            select(func.count(VoterEligibility.id))
            .join(Election, Election.id == VoterEligibility.election_id)
            .where(
                VoterEligibility.status == "eligible",
                Election.is_demo.is_(False),
            )
        ) or 0,
        "ballots": db.scalar(
            select(func.count(BallotSubmission.id))
            .join(Election, Election.id == BallotSubmission.election_id)
            .where(
                BallotSubmission.status == "accepted",
                Election.is_demo.is_(False),
            )
        ) or 0,
    }


@app.get("/api/admin/organizations")
def list_organizations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    require_super_admin(user)
    organizations = db.scalars(select(Organization).order_by(Organization.name)).all()
    return [
        {"id": org.id, "name": org.name, "slug": org.slug, "description": org.description}
        for org in organizations
    ]


@app.post("/api/admin/organizations", status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_super_admin(user)
    existing = db.scalar(select(Organization.id).where(
        (func.lower(Organization.slug) == payload.slug.lower())
        | (func.lower(Organization.name) == payload.name.lower())
    ))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Organization name or slug already exists")
    now = utc_now_naive()
    org = Organization(
        id=str(uuid4()),
        name=payload.name.strip(),
        slug=payload.slug.strip().lower(),
        description=payload.description,
        created_at=now,
    )
    db.add(org)
    db.commit()
    db.refresh(org)
    return {"id": org.id, "name": org.name, "slug": org.slug, "description": org.description}


@app.get("/api/admin/users")
def list_users(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    require_super_admin(user)
    users = db.scalars(select(User).order_by(User.full_name)).all()
    return [
        {
            "id": item.id,
            "full_name": item.full_name,
            "email": item.email,
            "role": item.role,
            "is_active": item.is_active,
            "organization_id": item.organization_id,
        }
        for item in users
    ]


@app.patch("/api/admin/users/{user_id}")
def update_user_status(
    user_id: str,
    payload: UserStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str | bool]:
    require_super_admin(user)
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == user.id:
        raise HTTPException(status_code=409, detail="You cannot change your own account status")
    target.is_active = payload.is_active
    db.add(AuditLog(
        id=str(uuid4()),
        actor_id=user.id,
        action="user_status_changed",
        details=json.dumps({"target_user_id": target.id, "is_active": target.is_active}),
        created_at=utc_now_naive(),
    ))
    db.commit()
    return {"id": target.id, "is_active": target.is_active}


@app.get("/api/admin/audit")
def list_audit(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    require_super_admin(user)
    logs = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all()
    return [
        {"id": log.id, "actor_id": log.actor_id, "action": log.action, "details": log.details, "created_at": log.created_at}
        for log in logs
    ]


@app.get("/api/notifications")
def list_notifications(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    items = db.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)
    ).all()
    return [
        {"id": item.id, "title": item.title, "message": item.message, "is_read": item.is_read, "created_at": item.created_at}
        for item in items
    ]


@app.post("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.is_read = True
    db.commit()
    return {"id": notification.id, "status": "read"}


@app.get("/api/participation")
def participation_history(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    rows = db.execute(
        select(BallotSubmission, Election)
        .join(Election, Election.id == BallotSubmission.election_id)
        .where(
            BallotSubmission.voter_id == user.id,
            Election.is_demo.is_(False),
        )
        .order_by(BallotSubmission.submitted_at.desc())
    ).all()
    return [
        {
            "election_id": election.id,
            "election_title": election.title,
            "submitted_at": ballot.submitted_at,
            "status": ballot.status,
            "reference": ballot.ballot_reference,
        }
        for ballot, election in rows
    ]


@app.post("/api/elections", response_model=ElectionResponse, status_code=status.HTTP_201_CREATED)
def create_election(
    payload: ElectionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ElectionResponse:
    require_election_officer(user)
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=422, detail="Election end time must follow start time")
    if user.role != "super_admin" and payload.organization_id != user.organization_id:
        raise HTTPException(status_code=403, detail="You cannot create elections for another organization")
    organization = db.get(Organization, payload.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    now = utc_now_naive()
    election = Election(
        id=str(uuid4()),
        title=payload.title.strip(),
        description=payload.description,
        organization_id=payload.organization_id,
        election_type=payload.election_type,
        status="draft",
        timezone="UTC",
        start_time=payload.start_time,
        end_time=payload.end_time,
        created_at=now,
        updated_at=now,
    )
    db.add(election)
    db.add(AuditLog(
        id=str(uuid4()),
        actor_id=user.id,
        action="election_created",
        details=json.dumps({"election_id": election.id, "status": "draft"}),
        created_at=now,
    ))
    db.commit()
    db.refresh(election)
    return ElectionResponse(
        id=election.id,
        title=election.title,
        description=election.description,
        status=election.status,
        start_time=election.start_time,
        end_time=election.end_time,
        has_voted=False,
    )


@app.post("/api/elections/{election_id}/lifecycle")
def change_election_lifecycle(
    election_id: str,
    payload: ElectionLifecycle,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    require_election_officer(user)
    election = db.get(Election, election_id)
    if election is None or election.is_demo or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    transitions = {
        "draft": {"review"},
        "review": {"scheduled", "draft"},
        "scheduled": {"active", "draft"},
        "active": {"closed"},
        "closed": {"result_review"},
        "result_review": {"published", "closed"},
        "published": {"archived"},
        "archived": set(),
    }
    if payload.status not in transitions.get(election.status, set()):
        raise HTTPException(status_code=409, detail=f"Cannot change election from {election.status} to {payload.status}")
    if payload.status in {"active", "closed"}:
        now = utc_now_naive()
        if payload.status == "active" and now < election.start_time:
            raise HTTPException(status_code=409, detail="Election start time has not arrived")
        if payload.status == "closed" and now < election.end_time:
            raise HTTPException(status_code=409, detail="Election end time has not arrived")
    previous = election.status
    election.status = payload.status
    election.updated_at = utc_now_naive()
    db.add(AuditLog(
        id=str(uuid4()),
        actor_id=user.id,
        action="election_lifecycle_changed",
        details=json.dumps({"election_id": election.id, "from": previous, "to": payload.status}),
        created_at=election.updated_at,
    ))
    db.commit()
    return {"id": election.id, "status": election.status}


@app.get("/api/elections", response_model=list[ElectionResponse])
def list_elections(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ElectionResponse]:
    query = select(Election).where(Election.is_demo.is_(False)).order_by(
        Election.start_time.desc()
    )
    if user.role != "super_admin":
        query = query.where(Election.organization_id == user.organization_id)
    elections = db.scalars(query).all()
    voted_ids = set(
        db.scalars(
            select(BallotSubmission.election_id).where(
                BallotSubmission.voter_id == user.id
            )
        ).all()
    )
    return [
        ElectionResponse(
            id=election.id,
            title=election.title,
            description=election.description,
            status=election.status,
            start_time=election.start_time,
            end_time=election.end_time,
            has_voted=election.id in voted_ids,
        )
        for election in elections
    ]


@app.get(
    "/api/elections/{election_id}/candidates",
    response_model=list[CandidateResponse],
)
def list_candidates(
    election_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CandidateResponse]:
    election = db.get(Election, election_id)
    if election is None or election.is_demo or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    candidates = db.scalars(
        select(Candidate)
        .where(
            Candidate.election_id == election_id,
            Candidate.is_approved.is_(True),
        )
        .order_by(Candidate.position, Candidate.full_name)
    ).all()
    return [candidate_response(candidate) for candidate in candidates]


@app.get(
    "/api/elections/{election_id}/candidates/manage",
    response_model=list[CandidateResponse],
)
def manage_candidates(
    election_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CandidateResponse]:
    require_election_officer(user)
    election = db.get(Election, election_id)
    if election is None or election.is_demo or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    candidates = db.scalars(
        select(Candidate)
        .where(Candidate.election_id == election_id)
        .order_by(Candidate.position, Candidate.full_name)
    ).all()
    return [candidate_response(candidate) for candidate in candidates]


@app.post("/api/elections/{election_id}/candidates", response_model=CandidateResponse, status_code=status.HTTP_201_CREATED)
def create_candidate(
    election_id: str,
    payload: CandidateCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    if election is None or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    require_editable_election(election)
    symbol = ensure_symbol_available(db, election_id, payload.symbol)
    now = utc_now_naive()
    candidate = Candidate(
        id=str(uuid4()),
        election_id=election_id,
        full_name=payload.full_name.strip(),
        position=payload.position.strip(),
        biography=payload.biography,
        manifesto=payload.manifesto,
        is_approved=False,
        symbol=symbol,
        department=payload.department.strip() if payload.department else None,
        class_name=payload.class_name.strip() if payload.class_name else None,
        created_at=now,
    )
    db.add(candidate)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That symbol is already assigned to another candidate in this election.",
        ) from error
    db.refresh(candidate)
    return candidate_response(candidate)


@app.patch(
    "/api/elections/{election_id}/candidates/{candidate_id}",
    response_model=CandidateResponse,
)
def update_candidate(
    election_id: str,
    candidate_id: str,
    payload: CandidateUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    changes = payload.model_dump(exclude_unset=True)
    for field in ("full_name", "position"):
        if field in changes and (
            changes[field] is None or not changes[field].strip()
        ):
            raise HTTPException(status_code=422, detail=f"Candidate {field} cannot be empty.")
    if "symbol" in changes:
        changes["symbol"] = ensure_symbol_available(
            db, election_id, changes["symbol"], exclude_candidate_id=candidate_id
        )
    for field in ("full_name", "position", "department", "class_name", "symbol"):
        if field in changes and isinstance(changes[field], str):
            changes[field] = changes[field].strip() or None
    for field, value in changes.items():
        setattr(candidate, field, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That symbol is already assigned to another candidate in this election.",
        ) from error
    db.refresh(candidate)
    return candidate_response(candidate)


@app.delete(
    "/api/elections/{election_id}/candidates/{candidate_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_candidate(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    if db.scalar(
        select(BallotSelection.id).where(BallotSelection.candidate_id == candidate.id).limit(1)
    ) is not None:
        raise HTTPException(
            status_code=409,
            detail="This candidate has recorded votes and cannot be deleted.",
        )
    db.delete(candidate)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(
    "/api/elections/{election_id}/candidates/{candidate_id}/photo",
    response_model=CandidateResponse,
)
async def upload_candidate_photo(
    election_id: str,
    candidate_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    image_data, mime_type = await read_candidate_image(file)
    candidate.profile_image_data = image_data
    candidate.profile_image_mime_type = mime_type
    candidate.profile_image = None
    db.commit()
    return candidate_response(candidate)


@app.delete(
    "/api/elections/{election_id}/candidates/{candidate_id}/photo",
    response_model=CandidateResponse,
)
def delete_candidate_photo(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    candidate.profile_image = None
    candidate.profile_image_data = None
    candidate.profile_image_mime_type = None
    db.commit()
    return candidate_response(candidate)


@app.post(
    "/api/elections/{election_id}/candidates/{candidate_id}/symbol-image",
    response_model=CandidateResponse,
)
async def upload_candidate_symbol_image(
    election_id: str,
    candidate_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    image_data, mime_type = await read_candidate_image(file)
    candidate.symbol_image_data = image_data
    candidate.symbol_image_mime_type = mime_type
    db.commit()
    return candidate_response(candidate)


@app.delete(
    "/api/elections/{election_id}/candidates/{candidate_id}/symbol-image",
    response_model=CandidateResponse,
)
def delete_candidate_symbol_image(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateResponse:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    require_editable_election(election)
    candidate.symbol_image_data = None
    candidate.symbol_image_mime_type = None
    db.commit()
    return candidate_response(candidate)


def candidate_asset_response(
    election_id: str,
    candidate_id: str,
    asset: str,
    user: User,
    db: Session,
) -> Response:
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or candidate is None
        or election.is_demo
        or candidate.election_id != election_id
        or not can_access_election(user, election)
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    if not candidate.is_approved and user.role not in {"election_officer", "super_admin"}:
        raise HTTPException(status_code=404, detail="Candidate not found")
    if asset == "photo":
        image_data = candidate.profile_image_data
        mime_type = candidate.profile_image_mime_type
    else:
        image_data = candidate.symbol_image_data
        mime_type = candidate.symbol_image_mime_type
    if image_data is None or mime_type is None:
        raise HTTPException(status_code=404, detail="Candidate image not found")
    return Response(
        content=image_data,
        media_type=mime_type,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/elections/{election_id}/candidates/{candidate_id}/photo")
def get_candidate_photo(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    return candidate_asset_response(election_id, candidate_id, "photo", user, db)


@app.get("/api/elections/{election_id}/candidates/{candidate_id}/symbol-image")
def get_candidate_symbol_image(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    return candidate_asset_response(election_id, candidate_id, "symbol", user, db)


@app.post("/api/elections/{election_id}/candidates/{candidate_id}/approval")
def approve_candidate(
    election_id: str,
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    require_election_officer(user)
    election = db.get(Election, election_id)
    candidate = db.get(Candidate, candidate_id)
    if (
        election is None
        or election.is_demo
        or candidate is None
        or candidate.election_id != election_id
    ):
        raise HTTPException(status_code=404, detail="Candidate not found")
    if not can_access_election(user, election):
        raise HTTPException(status_code=403, detail="Access denied")
    require_editable_election(election)
    if not candidate.symbol:
        raise HTTPException(
            status_code=409,
            detail="Assign a unique candidate symbol before approving this candidate.",
        )
    candidate.is_approved = True
    db.commit()
    return {"id": candidate.id, "status": "approved"}


@app.post("/api/elections/{election_id}/eligibility")
def set_eligibility(
    election_id: str,
    payload: EligibilityRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    require_election_officer(user)
    election = db.get(Election, election_id)
    voter = db.get(User, payload.voter_id)
    if election is None or election.is_demo or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    if election.status not in {"draft", "review", "scheduled"}:
        raise HTTPException(status_code=409, detail="Eligibility cannot be changed after voting starts")
    if voter is None or voter.organization_id != election.organization_id:
        raise HTTPException(status_code=404, detail="Eligible voter not found in this organization")
    if payload.status not in {"pending", "verified", "eligible", "suspended", "ineligible"}:
        raise HTTPException(status_code=422, detail="Invalid voter status")
    eligibility = db.scalar(
        select(VoterEligibility).where(
            VoterEligibility.election_id == election_id,
            VoterEligibility.voter_id == voter.id,
        )
    )
    now = utc_now_naive()
    if eligibility is None:
        eligibility = VoterEligibility(
            id=str(uuid4()),
            election_id=election_id,
            voter_id=voter.id,
            status=payload.status,
            voter_group=payload.voter_group,
            created_at=now,
        )
        db.add(eligibility)
    else:
        eligibility.status = payload.status
        eligibility.voter_group = payload.voter_group
    db.commit()
    return {"voter_id": voter.id, "status": payload.status}


@app.post(
    "/api/elections/{election_id}/ballots",
    response_model=BallotReceipt,
    status_code=status.HTTP_201_CREATED,
)
def submit_ballot(
    election_id: str,
    payload: BallotRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BallotReceipt:
    if user.role != "voter":
        raise HTTPException(status_code=403, detail="Only voter accounts can vote")
    election = db.get(Election, election_id)
    now = utc_now_naive()
    if (
        election is None
        or election.is_demo
        or not can_access_election(user, election)
        or election.status != "active"
        or now < election.start_time
        or now > election.end_time
    ):
        raise HTTPException(
            status_code=400, detail="This election is not currently accepting ballots"
        )
    eligibility = db.scalar(
        select(VoterEligibility).where(
            VoterEligibility.election_id == election_id,
            VoterEligibility.voter_id == user.id,
        )
    )
    if eligibility is None or eligibility.status != "eligible":
        raise HTTPException(status_code=403, detail="You are not eligible to vote in this election")
    existing_ballot = db.scalar(
        select(BallotSubmission.id).where(
            BallotSubmission.election_id == election_id,
            BallotSubmission.voter_id == user.id,
        )
    )
    if existing_ballot is not None:
        raise HTTPException(status_code=409, detail="You have already voted")

    positions = db.scalars(
        select(ElectionPosition.title).where(
            ElectionPosition.election_id == election_id
        )
    ).all()
    if not positions:
        positions = db.scalars(
            select(Candidate.position)
            .where(
                Candidate.election_id == election_id,
                Candidate.is_approved.is_(True),
            )
            .distinct()
        ).all()
    expected_positions = set(positions)
    if not expected_positions or set(payload.selections) != expected_positions:
        raise HTTPException(
            status_code=422,
            detail="Select exactly one approved candidate for every position",
        )

    candidates = db.scalars(
        select(Candidate).where(
            Candidate.election_id == election_id,
            Candidate.is_approved.is_(True),
            Candidate.id.in_(payload.selections.values()),
        )
    ).all()
    candidate_by_id = {candidate.id: candidate for candidate in candidates}
    for position, candidate_id in payload.selections.items():
        candidate = candidate_by_id.get(candidate_id)
        if candidate is None or candidate.position != position:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid candidate selection for position: {position}",
            )

    submitted_at = now
    ballot_id = str(uuid4())
    ballot = BallotSubmission(
        id=ballot_id,
        election_id=election_id,
        voter_id=user.id,
        ballot_reference=secrets.token_urlsafe(18),
        status="accepted",
        submitted_at=submitted_at,
    )
    db.add(ballot)
    for position, candidate_id in payload.selections.items():
        db.add(
            BallotSelection(
                id=str(uuid4()),
                ballot_id=ballot_id,
                position=position,
                candidate_id=candidate_id,
                created_at=submitted_at,
            )
        )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=user.id,
            action="ballot_submitted",
            details=json.dumps({"election_id": election_id}),
            created_at=submitted_at,
        )
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if "uq_ballot_submissions_voter_election" in str(error.orig) or (
            "ballot_submissions.election_id, ballot_submissions.voter_id"
            in str(error.orig)
        ):
            raise HTTPException(status_code=409, detail="You have already voted") from error
        raise
    return BallotReceipt(reference=ballot.ballot_reference, submitted_at=submitted_at)


@app.get("/api/elections/{election_id}/results", response_model=ElectionResults)
def election_results(
    election_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ElectionResults:
    election = db.get(Election, election_id)
    if election is None or election.is_demo or not can_access_election(user, election):
        raise HTTPException(status_code=404, detail="Election not found")
    if election.status not in {"published", "archived"}:
        raise HTTPException(
            status_code=409,
            detail="Results are available after the election office publishes them.",
        )
    rows = db.execute(
        select(
            Candidate.id,
            Candidate.full_name,
            Candidate.position,
            func.count(BallotSelection.id),
            Candidate.profile_image,
            Candidate.profile_image_data,
            Candidate.symbol,
            Candidate.symbol_image_data,
            Candidate.department,
            Candidate.class_name,
        )
        .outerjoin(
            BallotSelection, BallotSelection.candidate_id == Candidate.id
        )
        .where(
            Candidate.election_id == election_id,
            Candidate.is_approved.is_(True),
        )
        .group_by(
            Candidate.id,
            Candidate.full_name,
            Candidate.position,
            Candidate.profile_image,
            Candidate.profile_image_data,
            Candidate.symbol,
            Candidate.symbol_image_data,
            Candidate.department,
            Candidate.class_name,
        )
        .order_by(Candidate.position, Candidate.full_name)
    ).all()
    total_ballots = db.scalar(
        select(func.count(BallotSubmission.id)).where(
            BallotSubmission.election_id == election_id,
            BallotSubmission.status == "accepted",
        )
    ) or 0
    eligible_voters = db.scalar(
        select(func.count(VoterEligibility.id)).where(
            VoterEligibility.election_id == election_id,
            VoterEligibility.status == "eligible",
        )
    ) or 0
    return ElectionResults(
        election_id=election.id,
        election_title=election.title,
        total_ballots=total_ballots,
        eligible_voters=eligible_voters,
        turnout_percentage=(
            round(total_ballots / eligible_voters * 100, 2)
            if eligible_voters
            else None
        ),
        results=[
            ResultCandidate(
                candidate_id=row[0],
                candidate_name=row[1],
                position=row[2],
                votes=row[3],
                profile_image=(
                    f"/api/elections/{election.id}/candidates/{row[0]}/photo"
                    if row[5] is not None
                    else row[4]
                ),
                symbol=row[6],
                symbol_image=(
                    f"/api/elections/{election.id}/candidates/{row[0]}/symbol-image"
                    if row[7] is not None
                    else None
                ),
                department=row[8],
                class_name=row[9],
            )
            for row in rows
        ],
    )


@app.get("/")
def frontend() -> FileResponse:
    return FileResponse(frontend_dir / "index.html")


@app.get("/styles.css")
def frontend_styles() -> FileResponse:
    return FileResponse(frontend_dir / "styles.css", media_type="text/css")


@app.get("/app.js")
def frontend_script() -> FileResponse:
    return FileResponse(frontend_dir / "app.js", media_type="text/javascript")
