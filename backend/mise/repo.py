"""Data access: stores, staff and saved schedules.

API handlers call these functions; they translate between database rows and
the Pydantic models the solver uses.
"""

from __future__ import annotations

import zlib
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .evaluate import check_rules, paid_hours
from .fake_data import fake_staff
from .models import Rules, ScheduleRequest, Shift, Skill, Staff, Violation, Window
from .orm import ScheduleRow, ShiftRow, StaffRow, StoreRow, _now


class NotFound(Exception):
    pass


class Invalid(Exception):
    def __init__(self, message: str, violations: list[Violation] | None = None):
        super().__init__(message)
        self.violations = violations or []


# ---------- API schemas ----------

class StoreOut(BaseModel):
    id: int
    name: str
    open_hour: int
    close_hour: int
    staff_count: int
    demand_mode: str  # "forecast" (sales history) or "manual" (entered by hand)
    manual_demand: list[list[int]] | None


class StoreIn(BaseModel):
    """A new store without sales history: staffing is entered by hand."""

    name: str = Field(min_length=1, max_length=120)
    open_hour: int = Field(ge=0, le=23)
    close_hour: int = Field(ge=1, le=24)
    # Staff needed per open hour for a typical week; defaults to 2 everywhere.
    demand: list[list[int]] | None = None
    sample_team: bool = True

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name can't be blank")
        return v


class StoreUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    open_hour: int | None = Field(default=None, ge=0, le=23)
    close_hour: int | None = Field(default=None, ge=1, le=24)
    demand: list[list[int]] | None = None


class StaffIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    skills: set[Skill] = Field(default_factory=lambda: {Skill.CASHIER})
    hourly_wage: float = Field(gt=0, le=500)
    max_hours_per_week: int = Field(default=40, ge=0, le=80)
    availability: list[Window] = Field(default_factory=list)
    preferred: list[Window] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name can't be blank")
        return v


class StaffOut(Staff):
    store_id: int
    active: bool


class ScheduleIn(BaseModel):
    store_id: int
    week_start: date
    name: str = Field(min_length=1, max_length=200)
    shifts: list[Shift]
    status: str = Field(default="draft", pattern="^(draft|published)$")
    notes: str | None = None


class ScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    shifts: list[Shift] | None = None
    status: str | None = Field(default=None, pattern="^(draft|published)$")
    notes: str | None = None


class ScheduleSummary(BaseModel):
    id: int
    store_id: int
    week_start: date
    name: str
    status: str
    labor_cost: float
    shift_count: int
    updated_at: datetime


class ScheduleOut(ScheduleSummary):
    shifts: list[Shift]
    notes: str | None


# ---------- conversions ----------

def _staff_model(row: StaffRow) -> StaffOut:
    return StaffOut(
        id=row.id,
        name=row.name,
        skills=set(row.skills),
        hourly_wage=row.hourly_wage,
        max_hours_per_week=row.max_hours_per_week,
        availability=[Window(**w) for w in row.availability],
        preferred=[Window(**w) for w in row.preferred],
        store_id=row.store_id,
        active=row.active,
    )


def _windows(ws: list[Window]) -> list[dict]:
    return [w.model_dump() for w in sorted(ws, key=lambda w: (w.day, w.start))]


def _summary(row: ScheduleRow) -> dict:
    return dict(
        id=row.id, store_id=row.store_id, week_start=row.week_start, name=row.name,
        status=row.status, labor_cost=row.labor_cost, shift_count=len(row.shifts),
        updated_at=row.updated_at,
    )


def _schedule_out(row: ScheduleRow) -> ScheduleOut:
    shifts = [Shift(staff_id=s.staff_id, day=s.day, start=s.start, end=s.end) for s in row.shifts]
    return ScheduleOut(**_summary(row), shifts=shifts, notes=row.notes)


# ---------- stores ----------

def seed_stores(session: Session, stores: list[dict], staff_per_store: int = 12) -> int:
    """Create the dataset's stores with generated staff, if the database is empty."""
    if session.scalar(select(func.count(StoreRow.id))):
        return 0
    for s in stores:
        store = StoreRow(name=s["name"], open_hour=s["open_hour"], close_hour=s["close_hour"])
        session.add(store)
        session.flush()
        seed = zlib.crc32(s["name"].encode()) % 1000
        for person in fake_staff(staff_per_store, seed, s["open_hour"], s["close_hour"]):
            session.add(StaffRow(
                store_id=store.id,
                name=person.name,
                skills=sorted(k.value for k in person.skills),
                hourly_wage=person.hourly_wage,
                max_hours_per_week=person.max_hours_per_week,
                availability=_windows(person.availability),
                preferred=_windows(person.preferred),
            ))
    return len(stores)


def get_store(session: Session, store_id: int) -> StoreRow:
    store = session.get(StoreRow, store_id)
    if store is None:
        raise NotFound(f"store {store_id} not found")
    return store


def list_stores(session: Session) -> list[StoreOut]:
    counts = dict(session.execute(
        select(StaffRow.store_id, func.count(StaffRow.id)).where(StaffRow.active).group_by(StaffRow.store_id)
    ).all())
    return [_store_out(s, counts.get(s.id, 0)) for s in session.scalars(select(StoreRow).order_by(StoreRow.id))]


def _store_out(s: StoreRow, staff_count: int) -> StoreOut:
    return StoreOut(id=s.id, name=s.name, open_hour=s.open_hour, close_hour=s.close_hour,
                    staff_count=staff_count, demand_mode=s.demand_mode, manual_demand=s.manual_demand)


def _store_out_counted(session: Session, s: StoreRow) -> StoreOut:
    n = session.scalar(select(func.count(StaffRow.id)).where(StaffRow.store_id == s.id, StaffRow.active))
    return _store_out(s, n or 0)


def _check_demand(demand: list[list[int]], open_hour: int, close_hour: int) -> list[list[int]]:
    hours = close_hour - open_hour
    if len(demand) != 7 or any(len(row) != hours for row in demand):
        raise Invalid(f"staffing must be 7 days x {hours} open hours")
    if any(not 0 <= v <= 20 for row in demand for v in row):
        raise Invalid("staff needed per hour must be between 0 and 20")
    return [[int(v) for v in row] for row in demand]


def _resize_demand(demand: list[list[int]], old_open: int, new_open: int, new_close: int, fill: int = 1) -> list[list[int]]:
    """Keep the hours both ranges share; new hours get `fill`."""
    out = []
    for row in demand:
        by_hour = {old_open + i: v for i, v in enumerate(row)}
        out.append([by_hour.get(h, fill) for h in range(new_open, new_close)])
    return out


def _check_hours(open_hour: int, close_hour: int) -> None:
    if close_hour <= open_hour:
        raise Invalid("closing time must be after opening time")
    if close_hour - open_hour < 4:
        raise Invalid("a store must be open at least 4 hours (the shortest shift)")


def create_store(session: Session, data: StoreIn) -> StoreOut:
    _check_hours(data.open_hour, data.close_hour)
    if session.scalar(select(StoreRow).where(func.lower(StoreRow.name) == data.name.lower())):
        raise Invalid(f"there's already a store called {data.name!r}")
    hours = data.close_hour - data.open_hour
    demand = (_check_demand(data.demand, data.open_hour, data.close_hour) if data.demand is not None
              else [[2] * hours for _ in range(7)])
    store = StoreRow(name=data.name, open_hour=data.open_hour, close_hour=data.close_hour,
                     demand_mode="manual", manual_demand=demand)
    session.add(store)
    session.flush()
    if data.sample_team:
        seed = zlib.crc32(data.name.encode()) % 1000
        for person in fake_staff(12, seed, data.open_hour, data.close_hour):
            session.add(StaffRow(
                store_id=store.id, name=person.name, skills=sorted(k.value for k in person.skills),
                hourly_wage=person.hourly_wage, max_hours_per_week=person.max_hours_per_week,
                availability=_windows(person.availability), preferred=_windows(person.preferred),
            ))
        session.flush()
    return _store_out_counted(session, store)


def update_store(session: Session, store_id: int, data: StoreUpdate) -> StoreOut:
    store = get_store(session, store_id)
    if store.demand_mode != "manual":
        raise Invalid("stores with sales history get their staffing from the forecast")
    new_open = store.open_hour if data.open_hour is None else data.open_hour
    new_close = store.close_hour if data.close_hour is None else data.close_hour
    _check_hours(new_open, new_close)
    if data.name is not None and data.name.strip().lower() != store.name.lower():
        if session.scalar(select(StoreRow).where(func.lower(StoreRow.name) == data.name.strip().lower())):
            raise Invalid(f"there's already a store called {data.name!r}")
        store.name = data.name.strip()
    if data.demand is not None:
        store.manual_demand = _check_demand(data.demand, new_open, new_close)
    elif (new_open, new_close) != (store.open_hour, store.close_hour):
        store.manual_demand = _resize_demand(store.manual_demand or [], store.open_hour, new_open, new_close)
    store.open_hour, store.close_hour = new_open, new_close
    session.flush()
    return _store_out_counted(session, store)


def delete_store(session: Session, store_id: int) -> None:
    store = get_store(session, store_id)
    if store.demand_mode != "manual":
        raise Invalid("the dataset's stores can't be deleted")
    session.delete(store)
    session.flush()


def rules_for(store: StoreRow, **overrides) -> Rules:
    return Rules(open_hour=store.open_hour, close_hour=store.close_hour, **overrides)


# ---------- staff ----------

def list_staff(session: Session, store_id: int, include_inactive: bool = False) -> list[StaffOut]:
    get_store(session, store_id)
    q = select(StaffRow).where(StaffRow.store_id == store_id)
    if not include_inactive:
        q = q.where(StaffRow.active)
    return [_staff_model(r) for r in session.scalars(q.order_by(StaffRow.created_at, StaffRow.name))]


def get_staff(session: Session, staff_id: str) -> StaffOut:
    row = session.get(StaffRow, staff_id)
    if row is None:
        raise NotFound(f"staff {staff_id} not found")
    return _staff_model(row)


def _check_windows(store: StoreRow, data: StaffIn) -> None:
    for w in [*data.availability, *data.preferred]:
        if w.start < store.open_hour or w.end > store.close_hour:
            raise Invalid(f"{w.start}:00–{w.end}:00 is outside opening hours "
                          f"({store.open_hour}:00–{store.close_hour}:00)")


def create_staff(session: Session, store_id: int, data: StaffIn) -> StaffOut:
    store = get_store(session, store_id)
    _check_windows(store, data)
    row = StaffRow(
        store_id=store_id, name=data.name, skills=sorted(s.value for s in data.skills),
        hourly_wage=data.hourly_wage, max_hours_per_week=data.max_hours_per_week,
        availability=_windows(data.availability), preferred=_windows(data.preferred),
    )
    session.add(row)
    session.flush()
    return _staff_model(row)


def update_staff(session: Session, staff_id: str, data: StaffIn) -> StaffOut:
    row = session.get(StaffRow, staff_id)
    if row is None or not row.active:
        raise NotFound(f"staff {staff_id} not found")
    _check_windows(row.store, data)
    row.name = data.name
    row.skills = sorted(s.value for s in data.skills)
    row.hourly_wage = data.hourly_wage
    row.max_hours_per_week = data.max_hours_per_week
    row.availability = _windows(data.availability)
    row.preferred = _windows(data.preferred)
    session.flush()
    return _staff_model(row)


def set_availability(session: Session, staff_id: str, availability: list[Window], preferred: list[Window]) -> StaffOut:
    """Staff-facing update: only availability and preferences change."""
    current = get_staff(session, staff_id)
    data = StaffIn(name=current.name, skills=current.skills, hourly_wage=current.hourly_wage,
                   max_hours_per_week=current.max_hours_per_week,
                   availability=availability, preferred=preferred)
    return update_staff(session, staff_id, data)


def deactivate_staff(session: Session, staff_id: str) -> None:
    """Soft delete: saved schedules keep pointing at this person."""
    row = session.get(StaffRow, staff_id)
    if row is None or not row.active:
        raise NotFound(f"staff {staff_id} not found")
    row.active = False


# ---------- schedules ----------

def schedule_request(session: Session, store_id: int, demand: list[list[int]] | None = None,
                     include_inactive: bool = False, **extra) -> ScheduleRequest:
    store = get_store(session, store_id)
    rules = rules_for(store)
    hours = rules.close_hour - rules.open_hour
    staff = [Staff(**s.model_dump(exclude={"store_id", "active"}))
             for s in list_staff(session, store_id, include_inactive)]
    return ScheduleRequest(staff=staff, demand=demand or [[0] * hours for _ in range(7)], rules=rules, **extra)


def _validate_shifts(session: Session, store: StoreRow, shifts: list[Shift], publishing: bool) -> float:
    """Check shifts belong to this store's staff; when publishing, also enforce hard rules.
    Returns the labor cost."""
    staff = {r.id: r for r in session.scalars(select(StaffRow).where(StaffRow.store_id == store.id))}
    rules = rules_for(store)
    cost = 0.0
    for sh in shifts:
        if sh.staff_id not in staff:
            raise Invalid(f"staff {sh.staff_id} doesn't work at {store.name}")
        if sh.end <= sh.start:
            raise Invalid("a shift must end after it starts")
        cost += paid_hours(sh.start, sh.end, rules) * staff[sh.staff_id].hourly_wage
    if publishing:
        req = schedule_request(session, store.id, include_inactive=True)
        errors = [v for v in check_rules(req, shifts) if v.severity == "error"]
        inactive = sorted({staff[s.staff_id].name for s in shifts if not staff[s.staff_id].active})
        if inactive:
            errors.append(Violation(rule="inactive_staff", severity="error",
                                    message=f"No longer on the team: {', '.join(inactive)}"))
        if errors:
            raise Invalid("can't publish a schedule that breaks hard rules", errors)
    return round(cost, 2)


def _week_start(d: date) -> date:
    if d.weekday() != 0:
        raise Invalid("week_start must be a Monday")
    return d


def create_schedule(session: Session, data: ScheduleIn) -> ScheduleOut:
    store = get_store(session, data.store_id)
    cost = _validate_shifts(session, store, data.shifts, data.status == "published")
    row = ScheduleRow(store_id=store.id, week_start=_week_start(data.week_start), name=data.name,
                      status=data.status, labor_cost=cost, notes=data.notes,
                      shifts=[ShiftRow(**s.model_dump(exclude={"paid_hours"})) for s in data.shifts])
    session.add(row)
    session.flush()
    return _schedule_out(row)


def _get_schedule_row(session: Session, schedule_id: int) -> ScheduleRow:
    row = session.get(ScheduleRow, schedule_id)
    if row is None:
        raise NotFound(f"schedule {schedule_id} not found")
    return row


def get_schedule(session: Session, schedule_id: int) -> ScheduleOut:
    return _schedule_out(_get_schedule_row(session, schedule_id))


def update_schedule(session: Session, schedule_id: int, data: ScheduleUpdate) -> ScheduleOut:
    row = _get_schedule_row(session, schedule_id)
    store = get_store(session, row.store_id)
    shifts = data.shifts if data.shifts is not None else [
        Shift(staff_id=s.staff_id, day=s.day, start=s.start, end=s.end) for s in row.shifts
    ]
    status = data.status or row.status
    row.labor_cost = _validate_shifts(session, store, shifts, status == "published")
    if data.shifts is not None:
        row.shifts = [ShiftRow(**s.model_dump(exclude={"paid_hours"})) for s in shifts]
    if data.name is not None:
        row.name = data.name
    if data.notes is not None:
        row.notes = data.notes
    row.status = status
    row.updated_at = _now()
    session.flush()
    return _schedule_out(row)


def delete_schedule(session: Session, schedule_id: int) -> None:
    session.delete(_get_schedule_row(session, schedule_id))


def list_schedules(session: Session, store_id: int) -> list[ScheduleSummary]:
    get_store(session, store_id)
    rows = session.scalars(
        select(ScheduleRow).where(ScheduleRow.store_id == store_id)
        .order_by(ScheduleRow.week_start.desc(), ScheduleRow.updated_at.desc())
    )
    return [ScheduleSummary(**_summary(r)) for r in rows]


def published_schedule(session: Session, store_id: int, week_start: date | None = None) -> ScheduleOut | None:
    """The latest published schedule for a store (optionally for one week)."""
    q = select(ScheduleRow).where(ScheduleRow.store_id == store_id, ScheduleRow.status == "published")
    if week_start is not None:
        q = q.where(ScheduleRow.week_start == week_start)
    row = session.scalars(q.order_by(ScheduleRow.week_start.desc(), ScheduleRow.updated_at.desc())).first()
    return _schedule_out(row) if row else None
