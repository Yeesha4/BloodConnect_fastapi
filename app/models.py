from datetime import date, datetime
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column as col, relationship
from .db import Base

class User(Base):                      # everyone who logs in
    __tablename__ = "users"
    id: Mapped[int] = col(primary_key=True)
    full_name: Mapped[str] = col(String(100))
    email: Mapped[str] = col(String(150), unique=True, index=True)
    password_hash: Mapped[str] = col(String(200))
    phone: Mapped[str] = col(String(15))
    role: Mapped[str] = col(String(10))          # donor / recipient / admin
    is_active: Mapped[bool] = col(default=True)
    created_at: Mapped[datetime] = col(default=datetime.now)
    donor: Mapped["DonorProfile"] = relationship(back_populates="user", cascade="all, delete-orphan")
    recipient: Mapped["RecipientProfile"] = relationship(back_populates="user", cascade="all, delete-orphan")

class DonorProfile(Base):              # extra details of a donor
    __tablename__ = "donor_profiles"
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), unique=True)
    blood_group: Mapped[str] = col(String(3), index=True)
    age: Mapped[int]
    city: Mapped[str] = col(String(60))
    locality: Mapped[str] = col(String(60))
    pin_code: Mapped[str] = col(String(6))
    last_donation_date: Mapped[date | None]
    is_available: Mapped[bool] = col(default=True)
    verification: Mapped[str] = col(String(10), default="Pending")   # Pending / Verified / Rejected
    document: Mapped[str | None] = col(String(60))
    user: Mapped[User] = relationship(back_populates="donor")

class RecipientProfile(Base):          # extra details of a recipient
    __tablename__ = "recipient_profiles"
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), unique=True)
    city: Mapped[str] = col(String(60))
    locality: Mapped[str] = col(String(60))
    pin_code: Mapped[str] = col(String(6))
    user: Mapped[User] = relationship(back_populates="recipient")

class BloodRequest(Base):              # a request for blood
    __tablename__ = "blood_requests"
    id: Mapped[int] = col(primary_key=True)
    recipient_id: Mapped[int] = col(ForeignKey("users.id"))
    blood_group: Mapped[str] = col(String(3))
    units_required: Mapped[int]
    hospital_name: Mapped[str] = col(String(120))
    location: Mapped[str] = col(String(120))
    required_date: Mapped[date]
    description: Mapped[str] = col(Text, default="")
    status: Mapped[str] = col(String(10), default="Open")
    created_at: Mapped[datetime] = col(default=datetime.now)
    recipient: Mapped[User] = relationship()
    responses: Mapped[list["DonorResponse"]] = relationship(back_populates="request")

class DonorResponse(Base):             # a donor's reply to a request
    __tablename__ = "donor_responses"
    __table_args__ = (UniqueConstraint("donor_id", "request_id"),)   # one reply per donor
    id: Mapped[int] = col(primary_key=True)
    donor_id: Mapped[int] = col(ForeignKey("users.id"))
    request_id: Mapped[int] = col(ForeignKey("blood_requests.id"))
    status: Mapped[str] = col(String(10), default="Pending")
    responded_at: Mapped[datetime] = col(default=datetime.now)
    donor: Mapped[User] = relationship()
    request: Mapped[BloodRequest] = relationship(back_populates="responses")

class UserSession(Base):               # who is logged in
    __tablename__ = "sessions"
    token_hash: Mapped[str] = col(String(64), primary_key=True)
    user_id: Mapped[int | None] = col(ForeignKey("users.id"))
    csrf_token: Mapped[str] = col(String(64))
    expires_at: Mapped[datetime]
    user: Mapped[User | None] = relationship()