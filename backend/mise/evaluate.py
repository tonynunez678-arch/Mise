"""Check any schedule against the rules and compute its cost and coverage.

Used for the solver's own output and for schedules a manager edits by hand
(drag-and-drop in the UI), so both always get the same warnings.
"""

from __future__ import annotations

from .models import (
    DAYS,
    CoverageGap,
    Rules,
    ScheduleRequest,
    ScheduleResult,
    Shift,
    Violation,
)


def paid_hours(start: int, end: int, rules: Rules) -> float:
    length = end - start
    if length > rules.break_after_hours:
        return length - rules.break_length_hours
    return float(length)


def fmt_hour(h: int) -> str:
    h %= 24
    suffix = "am" if h < 12 else "pm"
    return f"{(h % 12) or 12}{suffix}"


def fmt_range(day: int, start: int, end: int) -> str:
    return f"{DAYS[day]} {fmt_hour(start)}–{fmt_hour(end)}"


def check_rules(req: ScheduleRequest, shifts: list[Shift]) -> list[Violation]:
    """Return every hard-rule violation in `shifts` (empty list = schedule is legal)."""
    rules = req.rules
    staff = {s.id: s for s in req.staff}
    out: list[Violation] = []
    by_person_day: dict[tuple[str, int], list[Shift]] = {}
    hours: dict[str, float] = {}

    for sh in shifts:
        s = staff.get(sh.staff_id)
        when = fmt_range(sh.day, sh.start, sh.end)
        if s is None:
            out.append(Violation(rule="unknown_staff", severity="error",
                                 message=f"{when}: unknown staff id {sh.staff_id!r}", day=sh.day))
            continue
        length = sh.end - sh.start
        if length <= 0:
            out.append(Violation(rule="shift_length", severity="error", staff_id=s.id, day=sh.day,
                                 message=f"{s.name} {when}: shift ends before it starts"))
            continue
        if not (rules.min_shift_hours <= length <= rules.max_shift_hours):
            out.append(Violation(
                rule="shift_length", severity="error", staff_id=s.id, day=sh.day,
                message=f"{s.name} {when}: {length}h shift (allowed {rules.min_shift_hours}–{rules.max_shift_hours}h)"))
        if sh.start < rules.open_hour or sh.end > rules.close_hour:
            out.append(Violation(rule="opening_hours", severity="error", staff_id=s.id, day=sh.day,
                                 message=f"{s.name} {when}: outside opening hours"))
        if not s.is_available(sh.day, sh.start, sh.end):
            out.append(Violation(rule="availability", severity="error", staff_id=s.id, day=sh.day,
                                 message=f"{s.name} isn't available {when}"))
        by_person_day.setdefault((s.id, sh.day), []).append(sh)
        hours[s.id] = hours.get(s.id, 0.0) + paid_hours(sh.start, sh.end, rules)

    for (sid, day), day_shifts in by_person_day.items():
        if len(day_shifts) > 1:
            out.append(Violation(rule="one_shift_per_day", severity="error", staff_id=sid, day=day,
                                 message=f"{staff[sid].name} has {len(day_shifts)} shifts on {DAYS[day]}"))

    for sid, h in hours.items():
        if h > staff[sid].max_hours_per_week:
            out.append(Violation(
                rule="max_hours", severity="error", staff_id=sid,
                message=f"{staff[sid].name} is at {h:g}h this week (max {staff[sid].max_hours_per_week}h)"))

    for (sid, day), day_shifts in by_person_day.items():
        nxt = by_person_day.get((sid, day + 1))
        if not nxt:
            continue
        rest = (24 - max(s.end for s in day_shifts)) + min(s.start for s in nxt)
        if rest < rules.min_rest_hours:
            out.append(Violation(
                rule="min_rest", severity="error", staff_id=sid, day=day + 1,
                message=f"{staff[sid].name} gets only {rest}h rest before {DAYS[day + 1]} (min {rules.min_rest_hours}h)"))

    if rules.require_barista_every_hour:
        for d in range(7):
            missing = [
                h for h in rules.open_hours
                if not any(sh.day == d and sh.start <= h < sh.end and sh.staff_id in staff
                           and staff[sh.staff_id].is_barista for sh in shifts)
            ]
            for start, end in _blocks(missing):
                out.append(Violation(rule="barista_coverage", severity="error", day=d,
                                     message=f"No trained barista {fmt_range(d, start, end)}"))
    return out


def _blocks(hours: list[int]) -> list[tuple[int, int]]:
    """Group sorted hours into contiguous (start, end) blocks."""
    blocks: list[tuple[int, int]] = []
    for h in hours:
        if blocks and blocks[-1][1] == h:
            blocks[-1] = (blocks[-1][0], h + 1)
        else:
            blocks.append((h, h + 1))
    return blocks


def coverage_matrix(req: ScheduleRequest, shifts: list[Shift]) -> list[list[int]]:
    rules = req.rules
    cov = [[0] * len(rules.open_hours) for _ in range(7)]
    for sh in shifts:
        for h in range(max(sh.start, rules.open_hour), min(sh.end, rules.close_hour)):
            cov[sh.day][h - rules.open_hour] += 1
    return cov


def evaluate(
    req: ScheduleRequest,
    shifts: list[Shift],
    status: str = "EVALUATED",
    solve_time_s: float = 0.0,
) -> ScheduleResult:
    """Score a schedule: cost, coverage vs. demand, rule violations."""
    rules = req.rules
    staff = {s.id: s for s in req.staff}
    shifts = [
        sh.model_copy(update={"paid_hours": paid_hours(sh.start, sh.end, rules)}) for sh in shifts
    ]
    shifts.sort(key=lambda s: (s.day, s.start, s.staff_id))

    hours_by_staff = {s.id: 0.0 for s in req.staff}
    labor_cost = 0.0
    for sh in shifts:
        if sh.staff_id in staff and sh.end > sh.start:
            hours_by_staff[sh.staff_id] += sh.paid_hours
            labor_cost += sh.paid_hours * staff[sh.staff_id].hourly_wage

    cov = coverage_matrix(req, shifts)
    gaps, under, over = [], 0, 0
    for d in range(7):
        for i, h in enumerate(rules.open_hours):
            need, have = req.demand[d][i], cov[d][i]
            if have < need:
                gaps.append(CoverageGap(day=d, hour=h, needed=need, scheduled=have))
            under += max(need - have, 0)
            over += max(have - need, 0)

    violations = check_rules(req, shifts)
    for d in range(7):
        short = [g.hour for g in gaps if g.day == d]
        for start, end in _blocks(short):
            violations.append(Violation(rule="understaffed", severity="warning", day=d,
                                        message=f"Understaffed {fmt_range(d, start, end)}"))
    if rules.labor_budget is not None and labor_cost > rules.labor_budget:
        violations.append(Violation(
            rule="labor_budget", severity="warning",
            message=f"Labor cost ${labor_cost:,.0f} is over the ${rules.labor_budget:,.0f} budget"))

    pct = None
    if req.forecast_revenue is not None:
        sales = sum(sum(day) for day in req.forecast_revenue)
        pct = round(labor_cost / sales, 4) if sales > 0 else None

    changed = None
    if req.previous is not None:
        before = {(s.staff_id, s.day, s.start, s.end) for s in req.previous}
        after = {(s.staff_id, s.day, s.start, s.end) for s in shifts}
        changed = len(before ^ after)

    return ScheduleResult(
        status=status,
        shifts=shifts,
        labor_cost=round(labor_cost, 2),
        hours_by_staff=hours_by_staff,
        understaffed_hours=under,
        overstaffed_hours=over,
        gaps=gaps,
        coverage=cov,
        labor_pct_of_sales=pct,
        violations=violations,
        changed_shifts=changed,
        solve_time_s=round(solve_time_s, 3),
    )
