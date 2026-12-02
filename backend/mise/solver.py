"""Weekly schedule builder using Google OR-Tools CP-SAT.

Approach: enumerate every candidate shift (day, start, end) that fits the
opening hours and shift-length rules, create one boolean per
(staff, candidate shift), then add constraints.

Hard rules (always hold):
  - a person only works inside their availability
  - at most one shift per person per day
  - weekly hours <= the person's max
  - minimum rest between a shift and the next day's shift
  - at least one trained barista every open hour

Soft goals (minimised in the objective):
  - understaffing vs. forecast demand (heavily penalised)
  - overstaffing vs. forecast demand
  - labor cost
"""

from __future__ import annotations

import time

from ortools.sat.python import cp_model

from .models import (
    CoverageGap,
    Rules,
    ScheduleRequest,
    ScheduleResult,
    Shift,
    Skill,
)


def candidate_shifts(rules: Rules) -> list[tuple[int, int]]:
    """All (start, end) pairs allowed within one day."""
    out = []
    for start in range(rules.open_hour, rules.close_hour):
        for length in range(rules.min_shift_hours, rules.max_shift_hours + 1):
            end = start + length
            if end <= rules.close_hour:
                out.append((start, end))
    return out


def paid_hours(start: int, end: int, rules: Rules) -> float:
    length = end - start
    if length > rules.break_after_hours:
        return length - rules.break_length_hours
    return float(length)


def build_schedule(req: ScheduleRequest) -> ScheduleResult:
    rules = req.rules
    shifts = candidate_shifts(rules)
    open_hours = range(rules.open_hour, rules.close_hour)
    model = cp_model.CpModel()

    # x[(staff_idx, day, shift_idx)] -> BoolVar. Only created when available.
    x: dict[tuple[int, int, int], cp_model.IntVar] = {}
    for si, s in enumerate(req.staff):
        for d in range(7):
            for k, (start, end) in enumerate(shifts):
                if s.is_available(d, start, end):
                    x[si, d, k] = model.new_bool_var(f"x_{s.id}_{d}_{start}_{end}")

    def vars_for(si: int, d: int):
        return [(k, v) for (s_, d_, k), v in x.items() if s_ == si and d_ == d]

    # Hours are scaled by 2 so half-hour breaks stay integers.
    scaled = [int(paid_hours(a, b, rules) * 2) for a, b in shifts]

    for si, s in enumerate(req.staff):
        # At most one shift per day.
        for d in range(7):
            model.add_at_most_one(v for _, v in vars_for(si, d))
        # Max weekly hours.
        model.add(
            sum(scaled[k] * v for (s_, _, k), v in x.items() if s_ == si)
            <= s.max_hours_per_week * 2
        )
        # Minimum rest between consecutive days (includes Sun -> next Mon not modelled).
        for d in range(6):
            for k1, v1 in vars_for(si, d):
                for k2, v2 in vars_for(si, d + 1):
                    rest = (24 - shifts[k1][1]) + shifts[k2][0]
                    if rest < rules.min_rest_hours:
                        model.add_bool_or([v1.Not(), v2.Not()])

    # Coverage per open hour.
    objective = []
    under_vars, over_vars = {}, {}
    for d in range(7):
        for hi, h in enumerate(open_hours):
            working = [
                v for (si, d_, k), v in x.items() if d_ == d and shifts[k][0] <= h < shifts[k][1]
            ]
            baristas = [
                v
                for (si, d_, k), v in x.items()
                if d_ == d
                and shifts[k][0] <= h < shifts[k][1]
                and Skill.BARISTA in req.staff[si].skills
            ]
            if rules.require_barista_every_hour:
                model.add(sum(baristas) >= 1)

            need = req.demand[d][hi]
            under = model.new_int_var(0, max(need, 0), f"under_{d}_{h}")
            over = model.new_int_var(0, len(req.staff), f"over_{d}_{h}")
            model.add(sum(working) + under - over == need)
            under_vars[d, h], over_vars[d, h] = under, over
            objective += [rules.understaff_penalty * under, rules.overstaff_penalty * over]

    # Labor cost (wage in cents x scaled hours, divided down to keep numbers small).
    for (si, d, k), v in x.items():
        cost = int(round(req.staff[si].hourly_wage * scaled[k] / 2))
        objective.append(rules.labor_cost_weight * cost * v)

    model.minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = rules.solver_time_limit_s
    solver.parameters.num_workers = 8
    t0 = time.perf_counter()
    status = solver.solve(model)
    elapsed = time.perf_counter() - t0

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return ScheduleResult(
            status=solver.status_name(status),
            shifts=[],
            labor_cost=0.0,
            hours_by_staff={},
            understaffed_hours=0,
            overstaffed_hours=0,
            gaps=[],
            solve_time_s=elapsed,
        )

    out_shifts: list[Shift] = []
    hours_by_staff = {s.id: 0.0 for s in req.staff}
    labor_cost = 0.0
    for (si, d, k), v in x.items():
        if solver.value(v):
            start, end = shifts[k]
            ph = paid_hours(start, end, rules)
            staff = req.staff[si]
            out_shifts.append(Shift(staff_id=staff.id, day=d, start=start, end=end, paid_hours=ph))
            hours_by_staff[staff.id] += ph
            labor_cost += ph * staff.hourly_wage
    out_shifts.sort(key=lambda s: (s.day, s.start, s.staff_id))

    gaps = []
    for (d, h), u in under_vars.items():
        if solver.value(u) > 0:
            need = req.demand[d][h - rules.open_hour]
            gaps.append(CoverageGap(day=d, hour=h, needed=need, scheduled=need - solver.value(u)))

    return ScheduleResult(
        status=solver.status_name(status),
        shifts=out_shifts,
        labor_cost=round(labor_cost, 2),
        hours_by_staff=hours_by_staff,
        understaffed_hours=sum(solver.value(u) for u in under_vars.values()),
        overstaffed_hours=sum(solver.value(o) for o in over_vars.values()),
        gaps=gaps,
        solve_time_s=round(elapsed, 3),
    )
