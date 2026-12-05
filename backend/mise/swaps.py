"""Staff self-service: my shifts, my availability, and shift swaps.

Swaps only apply to a store's *published* schedule. A swap moves one shift from
one person to another; every step re-checks the hard rules, so an approved swap
can never leave the schedule breaking one.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import repo
from .evaluate import check_rules, paid_hours
from .models import Shift, Violation
from .orm import ScheduleRow, StaffRow, SwapRequestRow, _now

OPEN, PENDING, APPROVED, DECLINED, CANCELLED = "open", "pending", "approved", "declined", "cancelled"
ACTIVE = (OPEN, PENDING)


class Conflict(Exception):
    pass


# ---------- schemas ----------

class MyShifts(BaseModel):
    schedule: repo.ScheduleSummary | None
    shifts: list[Shift]
    hours: float


class Candidate(BaseModel):
    staff_id: str
    name: str
    hours_after: float
    max_hours_per_week: int


class SwapIn(BaseModel):
    from_staff_id: str
    day: int = Field(ge=0, le=6)
    start: int
    end: int
    to_staff_id: str | None = None  # None = offer to anyone
    note: str | None = Field(default=None, max_length=500)


class ActorIn(BaseModel):
    staff_id: str


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class SwapOut(BaseModel):
    id: int
    schedule_id: int
    week_start: date
    from_staff_id: str
    from_name: str
    to_staff_id: str | None
    to_name: str | None
    day: int
    start: int
    end: int
    status: str
    note: str | None
    decision_note: str | None
    created_at: datetime
    updated_at: datetime


def _out(row: SwapRequestRow) -> SwapOut:
    return SwapOut(
        id=row.id, schedule_id=row.schedule_id, week_start=row.schedule.week_start,
        from_staff_id=row.from_staff_id, from_name=row.from_staff.name,
        to_staff_id=row.to_staff_id, to_name=row.to_staff.name if row.to_staff else None,
        day=row.day, start=row.start, end=row.end, status=row.status, note=row.note,
        decision_note=row.decision_note, created_at=row.created_at, updated_at=row.updated_at,
    )


# ---------- helpers ----------

def _active_staff(session: Session, staff_id: str) -> StaffRow:
    row = session.get(StaffRow, staff_id)
    if row is None or not row.active:
        raise repo.NotFound(f"staff {staff_id} not found")
    return row


def _current_published(session: Session, store_id: int) -> ScheduleRow | None:
    return session.scalars(
        select(ScheduleRow)
        .where(ScheduleRow.store_id == store_id, ScheduleRow.status == "published")
        .order_by(ScheduleRow.week_start.desc(), ScheduleRow.updated_at.desc())
    ).first()


def _shifts(schedule: ScheduleRow) -> list[Shift]:
    return [Shift(staff_id=s.staff_id, day=s.day, start=s.start, end=s.end) for s in schedule.shifts]


def _find(schedule: ScheduleRow, staff_id: str, day: int, start: int, end: int):
    return next(
        (s for s in schedule.shifts if (s.staff_id, s.day, s.start, s.end) == (staff_id, day, start, end)),
        None,
    )


def _violations_if_moved(session: Session, schedule: ScheduleRow, shift: Shift, to_staff_id: str) -> list[Violation]:
    """Hard-rule errors the schedule would have if `shift` went to `to_staff_id`."""
    req = repo.schedule_request(session, schedule.store_id, include_inactive=True)
    moved, done = [], False
    for s in _shifts(schedule):
        if not done and (s.staff_id, s.day, s.start, s.end) == (shift.staff_id, shift.day, shift.start, shift.end):
            moved.append(s.model_copy(update={"staff_id": to_staff_id}))
            done = True
        else:
            moved.append(s)
    before = {(v.rule, v.message) for v in check_rules(req, _shifts(schedule)) if v.severity == "error"}
    return [v for v in check_rules(req, moved) if v.severity == "error" and (v.rule, v.message) not in before]


# ---------- staff-facing ----------

def my_shifts(session: Session, staff_id: str) -> MyShifts:
    me = _active_staff(session, staff_id)
    sched = _current_published(session, me.store_id)
    if sched is None:
        return MyShifts(schedule=None, shifts=[], hours=0)
    rules = repo.rules_for(me.store)
    mine = [s for s in _shifts(sched) if s.staff_id == staff_id]
    for s in mine:
        s.paid_hours = paid_hours(s.start, s.end, rules)
    return MyShifts(
        schedule=repo.ScheduleSummary(**repo._summary(sched)),
        shifts=mine,
        hours=sum(s.paid_hours or 0 for s in mine),
    )


def candidates(session: Session, staff_id: str, day: int, start: int, end: int) -> list[Candidate]:
    """Coworkers who could take this shift without breaking any hard rule."""
    me = _active_staff(session, staff_id)
    sched = _current_published(session, me.store_id)
    if sched is None or _find(sched, staff_id, day, start, end) is None:
        raise repo.NotFound("that shift isn't in the published schedule")
    shift = Shift(staff_id=staff_id, day=day, start=start, end=end)
    rules = repo.rules_for(me.store)
    hours: dict[str, float] = {}
    for s in sched.shifts:
        hours[s.staff_id] = hours.get(s.staff_id, 0) + paid_hours(s.start, s.end, rules)
    out = []
    for p in repo.list_staff(session, me.store_id):
        if p.id == staff_id:
            continue
        if not _violations_if_moved(session, sched, shift, p.id):
            out.append(Candidate(
                staff_id=p.id, name=p.name, max_hours_per_week=p.max_hours_per_week,
                hours_after=hours.get(p.id, 0) + paid_hours(start, end, rules),
            ))
    return sorted(out, key=lambda c: c.hours_after)


def create_swap(session: Session, data: SwapIn) -> SwapOut:
    me = _active_staff(session, data.from_staff_id)
    sched = _current_published(session, me.store_id)
    if sched is None or _find(sched, me.id, data.day, data.start, data.end) is None:
        raise repo.NotFound("that shift isn't in the published schedule")
    dup = session.scalars(select(SwapRequestRow).where(
        SwapRequestRow.schedule_id == sched.id, SwapRequestRow.from_staff_id == me.id,
        SwapRequestRow.day == data.day, SwapRequestRow.start == data.start, SwapRequestRow.end == data.end,
        SwapRequestRow.status.in_(ACTIVE),
    )).first()
    if dup:
        raise Conflict("there's already an active swap request for this shift")
    status = OPEN
    if data.to_staff_id is not None:
        other = _active_staff(session, data.to_staff_id)
        if other.store_id != me.store_id or other.id == me.id:
            raise repo.Invalid("pick a coworker from your store")
        errors = _violations_if_moved(session, sched, Shift(staff_id=me.id, day=data.day, start=data.start, end=data.end), other.id)
        if errors:
            raise repo.Invalid(f"{other.name} can't take this shift", errors)
        status = PENDING
    row = SwapRequestRow(schedule_id=sched.id, from_staff_id=me.id, to_staff_id=data.to_staff_id,
                         day=data.day, start=data.start, end=data.end, status=status, note=data.note)
    session.add(row)
    session.flush()
    return _out(row)


def _get(session: Session, swap_id: int) -> SwapRequestRow:
    row = session.get(SwapRequestRow, swap_id)
    if row is None:
        raise repo.NotFound(f"swap request {swap_id} not found")
    return row


def take_swap(session: Session, swap_id: int, staff_id: str) -> SwapOut:
    """A coworker volunteers for an open offer; it then waits for the manager."""
    row = _get(session, swap_id)
    taker = _active_staff(session, staff_id)
    if row.status != OPEN:
        raise Conflict("this shift is no longer open")
    if taker.id == row.from_staff_id or taker.store_id != row.from_staff.store_id:
        raise repo.Invalid("you can't take this shift")
    shift = Shift(staff_id=row.from_staff_id, day=row.day, start=row.start, end=row.end)
    errors = _violations_if_moved(session, row.schedule, shift, taker.id)
    if errors:
        raise repo.Invalid(f"{taker.name} can't take this shift", errors)
    row.to_staff_id, row.status = taker.id, PENDING
    session.flush()
    return _out(row)


def cancel_swap(session: Session, swap_id: int, staff_id: str) -> SwapOut:
    row = _get(session, swap_id)
    if row.from_staff_id != staff_id:
        raise repo.Invalid("only the person who asked can cancel")
    if row.status not in ACTIVE:
        raise Conflict(f"this request is already {row.status}")
    row.status = CANCELLED
    session.flush()
    return _out(row)


# ---------- manager ----------

def list_swaps(session: Session, store_id: int, status: str | None = None, staff_id: str | None = None) -> list[SwapOut]:
    repo.get_store(session, store_id)
    q = (select(SwapRequestRow).join(ScheduleRow, SwapRequestRow.schedule_id == ScheduleRow.id)
         .where(ScheduleRow.store_id == store_id))
    if status:
        q = q.where(SwapRequestRow.status.in_(status.split(",")))
    if staff_id:
        q = q.where((SwapRequestRow.from_staff_id == staff_id) | (SwapRequestRow.to_staff_id == staff_id)
                    | (SwapRequestRow.status == OPEN))
    return [_out(r) for r in session.scalars(q.order_by(SwapRequestRow.created_at.desc()))]


def approve_swap(session: Session, swap_id: int, note: str | None = None) -> SwapOut:
    row = _get(session, swap_id)
    if row.status != PENDING or row.to_staff_id is None:
        raise Conflict("only requests with a coworker lined up can be approved")
    sched = row.schedule
    shift_row = _find(sched, row.from_staff_id, row.day, row.start, row.end)
    if shift_row is None:
        raise Conflict("the schedule changed and this shift no longer exists")
    shift = Shift(staff_id=row.from_staff_id, day=row.day, start=row.start, end=row.end)
    errors = _violations_if_moved(session, sched, shift, row.to_staff_id)
    if errors:
        raise repo.Invalid("approving this would break a hard rule", errors)
    shift_row.staff_id = row.to_staff_id
    rules = repo.rules_for(repo.get_store(session, sched.store_id))
    wages = {s.id: s.hourly_wage for s in session.scalars(select(StaffRow).where(StaffRow.store_id == sched.store_id))}
    sched.labor_cost = round(sum(paid_hours(s.start, s.end, rules) * wages[s.staff_id] for s in sched.shifts), 2)
    sched.updated_at = _now()
    row.status, row.decision_note = APPROVED, note
    # Other active requests for the same shift are now moot.
    for other in session.scalars(select(SwapRequestRow).where(
        SwapRequestRow.schedule_id == sched.id, SwapRequestRow.id != row.id,
        SwapRequestRow.from_staff_id == row.from_staff_id, SwapRequestRow.day == row.day,
        SwapRequestRow.start == row.start, SwapRequestRow.end == row.end, SwapRequestRow.status.in_(ACTIVE),
    )):
        other.status = CANCELLED
    session.flush()
    return _out(row)


def decline_swap(session: Session, swap_id: int, note: str | None = None) -> SwapOut:
    row = _get(session, swap_id)
    if row.status not in ACTIVE:
        raise Conflict(f"this request is already {row.status}")
    row.status, row.decision_note = DECLINED, note
    session.flush()
    return _out(row)
