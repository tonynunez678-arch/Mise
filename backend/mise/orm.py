"""Database tables."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _short_id() -> str:
    return uuid.uuid4().hex[:10]


class Base(DeclarativeBase):
    pass


class StoreRow(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    open_hour: Mapped[int] = mapped_column(Integer)
    close_hour: Mapped[int] = mapped_column(Integer)
    # "forecast": demand comes from the sales forecast (stores in the dataset).
    # "manual": the manager enters staff needed per hour for a typical week.
    demand_mode: Mapped[str] = mapped_column(String(20), default="forecast", server_default="forecast")
    manual_demand: Mapped[list[list[int]] | None] = mapped_column(JSON, nullable=True)

    staff: Mapped[list[StaffRow]] = relationship(
        back_populates="store", order_by="StaffRow.created_at", passive_deletes=True
    )


class StaffRow(Base):
    __tablename__ = "staff"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_short_id)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    hourly_wage: Mapped[float] = mapped_column(Float)
    max_hours_per_week: Mapped[int] = mapped_column(Integer, default=40)
    # Lists of {"day", "start", "end"} windows.
    availability: Mapped[list[dict]] = mapped_column(JSON, default=list)
    preferred: Mapped[list[dict]] = mapped_column(JSON, default=list)
    # Removed staff are kept (inactive) so saved schedules still show their names.
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    store: Mapped[StoreRow] = relationship(back_populates="staff")


class ScheduleRow(Base):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | published
    labor_cost: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    shifts: Mapped[list[ShiftRow]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        order_by="(ShiftRow.day, ShiftRow.start, ShiftRow.staff_id)",
    )


class ShiftRow(Base):
    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"), index=True)
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.id"), index=True)
    day: Mapped[int] = mapped_column(Integer)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)

    schedule: Mapped[ScheduleRow] = relationship(back_populates="shifts")


class SwapRequestRow(Base):
    """A request to hand a shift to a coworker.

    The shift is stored by its details (not a foreign key) because editing a
    schedule replaces its shift rows; approval re-finds the shift and fails
    cleanly if it has changed.

    status: open (offered to anyone) -> pending (a coworker will take it)
            -> approved | declined; or cancelled by the requester.
    """

    __tablename__ = "swap_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"), index=True)
    from_staff_id: Mapped[str] = mapped_column(ForeignKey("staff.id"), index=True)
    to_staff_id: Mapped[str | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    day: Mapped[int] = mapped_column(Integer)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    schedule: Mapped[ScheduleRow] = relationship()
    from_staff: Mapped[StaffRow] = relationship(foreign_keys=[from_staff_id])
    to_staff: Mapped[StaffRow | None] = relationship(foreign_keys=[to_staff_id])
