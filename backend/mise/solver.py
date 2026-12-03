"""Weekly schedule builder using Google OR-Tools CP-SAT.

Approach: enumerate every candidate shift (day, start, end) that fits the
opening hours and shift-length rules, create one yes/no variable per
(staff member, candidate shift), then add constraints and an objective.

Hard rules (always hold, or the solver reports INFEASIBLE):
  - a person only works inside their availability
  - at most one shift per person per day
  - weekly hours <= the person's max
  - minimum rest between a shift and the next day's shift
  - at least one trained barista every open hour

Soft goals (weighted and minimised together):
  - understaffing vs. forecast demand (heavily penalised)
  - overstaffing vs. forecast demand
  - labor cost, and going over the labor budget
  - shifts outside someone's preferred windows
  - unfair spread of weekend and closing shifts
  - when re-solving (`previous` given): changes to the existing schedule
"""

from __future__ import annotations

import time
from collections import defaultdict

from ortools.sat.python import cp_model

from .evaluate import evaluate, paid_hours
from .explain import explain
from .models import WEEKEND, Rules, ScheduleRequest, ScheduleResult, Shift


def candidate_shifts(rules: Rules) -> list[tuple[int, int]]:
    """All (start, end) pairs allowed within one day."""
    out = []
    for start in rules.open_hours:
        for length in range(rules.min_shift_hours, rules.max_shift_hours + 1):
            end = start + length
            if end <= rules.close_hour:
                out.append((start, end))
    return out


def build_schedule(req: ScheduleRequest) -> ScheduleResult:
    rules = req.rules
    shifts = candidate_shifts(rules)
    model = cp_model.CpModel()

    # x[(staff_idx, day, shift_idx)] -> BoolVar. Only created when the person is available.
    x: dict[tuple[int, int, int], cp_model.IntVar] = {}
    by_person_day: dict[tuple[int, int], list[tuple[int, cp_model.IntVar]]] = defaultdict(list)
    for si, s in enumerate(req.staff):
        for d in range(7):
            for k, (start, end) in enumerate(shifts):
                if s.is_available(d, start, end):
                    v = model.new_bool_var(f"x_{s.id}_{d}_{start}_{end}")
                    x[si, d, k] = v
                    by_person_day[si, d].append((k, v))

    # Hours are scaled by 2 so half-hour breaks stay integers.
    scaled = [int(paid_hours(a, b, rules) * 2) for a, b in shifts]
    objective = []

    for si, s in enumerate(req.staff):
        for d in range(7):
            model.add_at_most_one(v for _, v in by_person_day[si, d])
        model.add(
            sum(scaled[k] * v for d in range(7) for k, v in by_person_day[si, d])
            <= s.max_hours_per_week * 2
        )
        for d in range(6):
            for k1, v1 in by_person_day[si, d]:
                for k2, v2 in by_person_day[si, d + 1]:
                    rest = (24 - shifts[k1][1]) + shifts[k2][0]
                    if rest < rules.min_rest_hours:
                        model.add_bool_or([v1.Not(), v2.Not()])

    # Coverage per open hour.
    working: dict[tuple[int, int], list] = defaultdict(list)
    baristas: dict[tuple[int, int], list] = defaultdict(list)
    for (si, d, k), v in x.items():
        start, end = shifts[k]
        for h in range(start, end):
            working[d, h].append(v)
            if req.staff[si].is_barista:
                baristas[d, h].append(v)

    for d in range(7):
        for i, h in enumerate(rules.open_hours):
            if rules.require_barista_every_hour:
                model.add(sum(baristas[d, h]) >= 1)
            need = req.demand[d][i]
            under = model.new_int_var(0, max(need, 0), f"under_{d}_{h}")
            over = model.new_int_var(0, len(req.staff), f"over_{d}_{h}")
            model.add(sum(working[d, h]) + under - over == need)
            objective += [rules.understaff_penalty * under, rules.overstaff_penalty * over]

    # Labor cost in whole dollars, plus optional budget.
    cost_terms = []
    for (si, d, k), v in x.items():
        cost_terms.append(int(round(req.staff[si].hourly_wage * scaled[k] / 2)) * v)
    total_cost = sum(cost_terms)
    objective.append(rules.labor_cost_weight * total_cost)
    if rules.labor_budget is not None:
        over_budget = model.new_int_var(0, 10**7, "over_budget")
        model.add(over_budget >= total_cost - int(rules.labor_budget))
        objective.append(rules.over_budget_penalty * over_budget)

    # Preferences: penalise shifts outside a person's preferred windows.
    for (si, d, k), v in x.items():
        if not req.staff[si].prefers(d, *shifts[k]):
            objective.append(rules.preference_penalty * v)

    # Fairness: minimise the most weekend / closing shifts any one person gets.
    for name, is_kind in (
        ("weekend", lambda d, k: d in WEEKEND),
        ("closing", lambda d, k: shifts[k][1] == rules.close_hour),
    ):
        most = model.new_int_var(0, 7, f"max_{name}")
        for si in range(len(req.staff)):
            count = [v for d in range(7) for k, v in by_person_day[si, d] if is_kind(d, k)]
            if count:
                model.add(sum(count) <= most)
        objective.append(rules.fairness_penalty * most)

    # Re-solve: keep the previous schedule where possible.
    if req.previous is not None:
        idx = {s.id: i for i, s in enumerate(req.staff)}
        shift_idx = {sh: k for k, sh in enumerate(shifts)}
        kept: set[tuple[int, int, int]] = set()
        for p in req.previous:
            key = (idx.get(p.staff_id), p.day, shift_idx.get((p.start, p.end)))
            if key in x:
                kept.add(key)
                objective.append(rules.change_penalty * (1 - x[key]))
        prev_days = {(idx.get(p.staff_id), p.day) for p in req.previous}
        for (si, d, k), v in x.items():
            if (si, d) not in prev_days:
                objective.append(rules.change_penalty * v)

    model.minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = rules.solver_time_limit_s
    solver.parameters.num_workers = rules.solver_workers
    solver.parameters.random_seed = 0
    if rules.deterministic:
        solver.parameters.interleave_search = True
        solver.parameters.max_deterministic_time = rules.solver_time_limit_s
        solver.parameters.max_time_in_seconds = rules.solver_time_limit_s * 6
    t0 = time.perf_counter()
    status = solver.solve(model)
    elapsed = time.perf_counter() - t0

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return ScheduleResult(
            status=solver.status_name(status), shifts=[], labor_cost=0.0, hours_by_staff={},
            understaffed_hours=0, overstaffed_hours=0, gaps=[], solve_time_s=round(elapsed, 3),
            explanations=_infeasible_hints(req),
        )

    chosen = [
        Shift(staff_id=req.staff[si].id, day=d, start=shifts[k][0], end=shifts[k][1])
        for (si, d, k), v in x.items()
        if solver.value(v)
    ]
    result = evaluate(req, chosen, status=solver.status_name(status), solve_time_s=elapsed)
    result.explanations = explain(req, result)
    return result


def _infeasible_hints(req: ScheduleRequest) -> list[str]:
    """Cheap checks that point at the usual reasons a week can't be scheduled."""
    from .models import DAYS

    rules = req.rules
    hints = []
    if rules.require_barista_every_hour:
        for d in range(7):
            for h in rules.open_hours:
                if not any(s.is_barista and any(a.day == d and a.start <= h < a.end for a in s.availability)
                           for s in req.staff):
                    hints.append(f"No barista is available {DAYS[d]} at {h}:00")
                    break
    if not hints:
        hints.append("Hard rules conflict: check barista availability, max hours and rest rules")
    return hints
