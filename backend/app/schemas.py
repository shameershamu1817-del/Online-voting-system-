from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    role: str
    organization_id: str | None = None


class ElectionResponse(BaseModel):
    id: str
    title: str
    description: str
    status: str
    start_time: datetime
    end_time: datetime
    has_voted: bool


class CandidateResponse(BaseModel):
    id: str
    full_name: str
    position: str
    biography: str
    manifesto: str
    profile_image: str | None
    symbol: str | None = None
    symbol_image: str | None = None
    department: str | None = None
    class_name: str | None = None
    is_approved: bool = False


class BallotRequest(BaseModel):
    selections: dict[str, str] = Field(min_length=1)


class BallotReceipt(BaseModel):
    reference: str
    submitted_at: datetime


class ResultCandidate(BaseModel):
    candidate_id: str
    candidate_name: str
    position: str
    votes: int
    profile_image: str | None = None
    symbol: str | None = None
    symbol_image: str | None = None
    department: str | None = None
    class_name: str | None = None


class ElectionResults(BaseModel):
    election_id: str
    election_title: str
    total_ballots: int
    eligible_voters: int
    turnout_percentage: float | None
    results: list[ResultCandidate]


class RegistrationRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    mobile: str = Field(min_length=5, max_length=50)
    password: str = Field(min_length=8, max_length=256)
    organization_slug: str = Field(min_length=2, max_length=100)


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100)
    description: str | None = None


class ElectionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(max_length=5000)
    organization_id: str
    election_type: str = "general"
    start_time: datetime
    end_time: datetime


class ElectionLifecycle(BaseModel):
    status: str


class CandidateCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    position: str = Field(min_length=2, max_length=200)
    biography: str = ""
    manifesto: str = ""
    symbol: str | None = Field(default=None, max_length=80)
    department: str | None = Field(default=None, max_length=200)
    class_name: str | None = Field(default=None, max_length=100)


class CandidateUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    position: str | None = Field(default=None, min_length=2, max_length=200)
    biography: str | None = None
    manifesto: str | None = None
    symbol: str | None = Field(default=None, max_length=80)
    department: str | None = Field(default=None, max_length=200)
    class_name: str | None = Field(default=None, max_length=100)


class PasswordResetRequest(BaseModel):
    email: EmailStr
    new_password: str = Field(min_length=8, max_length=256)


class UserStatusUpdate(BaseModel):
    is_active: bool
