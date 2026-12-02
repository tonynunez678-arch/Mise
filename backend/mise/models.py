"""Core domain models for Mise.

Time is modelled in whole hours. Days are 0 (Monday) through 6 (Sunday).
An hour slot `h` means the hour starting at h:00, so a shift with
start=8, end=12 covers the 8, 9, 10 and 11 o'clock slots.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class Skill(str, Enum):
    BARISTA = "barista"
    CASHIER = "cashier"
    KITCHEN = "kitchen"


class Availability(BaseModel):
    """A window in which a staff member can work on a given day."""

    day: int = Field(ge=0, le=6)
    start: int = Field(ge=0, le=24)
    end: int = Field(ge=0, le=24)

    @model_validator(mode="after")
    def _check_order(self) -> "Availability":
        if self.end <= self.start:
            raise ValueError("availability end must be after start")
        return self


class Staff(BaseModel):
    id: str
    name: str
    skills: set[Skill]
    hourly_wage: float = Field(gt=0)
    max_hours_per_week: int = Field(default=40, ge=0)
    availability: list[Availability] = Field(default_factory=list)

    def is_available(self, day: int, start: int, end: int) -> bool:
        return any(
            a.day == day and a.start <= start and end <= a.end for a in self.availability
        )


class Rules(BaseModel):
    """Hard rules and solver settings. Defaults are reasonable for a small cafe."""

    open_hour: int = 7
    close_hour: int = 19
    min_shift_hours: int = 4
    max_shift_hours: int = 8
    min_rest_hours: int = 10
    # Shifts longer than this get an unpaid break (in hours) deducted from paid time.
    break_after_hours: int = 6
    break_length_hours: float = 0.5
    require_barista_every_hour: bool = True
    solver_time_limit_s: float = 10.0
    # Soft-goal weights (higher = matters more).
    understaff_penalty: int = 1000
    overstaff_penalty: int = 50
    labor_cost_weight: int = 1


class ScheduleRequest(BaseModel):
    staff: list[Staff]
    # demand[day][hour_index] = staff needed, where hour_index 0 == rules.open_hour.
    demand: list[list[int]]
    rules: Rules = Field(default_factory=Rules)

    @model_validator(mode="after")
    def _check_demand_shape(self) -> "ScheduleRequest":
        hours = self.rules.close_hour - self.rules.open_hour
        if len(self.demand) != 7 or any(len(d) != hours for d in self.demand):
            raise ValueError(f"demand must be 7 days x {hours} open hours")
        return self


class Shift(BaseModel):
    staff_id: str
    day: int
    start: int
    end: int
    paid_hours: float


class CoverageGap(BaseModel):
    day: int
    hour: int
    needed: int
    scheduled: int


class ScheduleResult(BaseModel):
    status: str
    shifts: list[Shift]
    labor_cost: float
    hours_by_staff: dict[str, float]
    understaffed_hours: int
    overstaffed_hours: int
    gaps: list[CoverageGap]
    solve_time_s: float
