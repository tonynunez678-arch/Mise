"""Validator, preferences, fairness and re-solve behaviour."""

from mise.evaluate import check_rules, evaluate
from mise.fake_data import fake_request
from mise.models import Rules, ScheduleRequest, Shift, Skill, Staff, Window
from mise.solver import build_schedule


def _cafe(**rules):
    req = fake_request()
    if rules:
        req = req.model_copy(update={"rules": req.rules.model_copy(update=rules)})
    return req


def _rules_of(violations):
    return {v.rule for v in violations}


def test_solver_output_has_no_hard_violations():
    req = _cafe()
    result = build_schedule(req)
    assert [v for v in result.violations if v.severity == "error"] == []
    assert result.explanations


def test_validator_flags_each_hard_rule():
    req = _cafe()
    s = req.staff[0]
    off_day = next(d for d in range(7) if not any(a.day == d for a in s.availability))
    on_days = sorted(a.day for a in s.availability)
    d1, d2 = next((a, b) for a, b in zip(on_days, on_days[1:]) if b == a + 1)
    shifts = [
        Shift(staff_id=s.id, day=off_day, start=8, end=12),  # not available
        Shift(staff_id=s.id, day=d1, start=7, end=9),  # too short
        Shift(staff_id=s.id, day=d1, start=11, end=19),  # second shift that day; ends 7pm
        Shift(staff_id=s.id, day=d2, start=7, end=11),  # 12h rest is fine...
        Shift(staff_id="ghost", day=0, start=8, end=12),
    ]
    found = _rules_of(check_rules(req, shifts))
    assert {"availability", "shift_length", "one_shift_per_day", "unknown_staff", "barista_coverage"} <= found


def test_validator_flags_short_rest_and_max_hours():
    rules = Rules(open_hour=6, close_hour=24, min_rest_hours=10)
    full = [Window(day=d, start=6, end=24) for d in range(7)]
    s = Staff(id="a", name="Ana", skills={Skill.BARISTA}, hourly_wage=20, max_hours_per_week=10, availability=full)
    hours = rules.close_hour - rules.open_hour
    req = ScheduleRequest(staff=[s], demand=[[1] * hours for _ in range(7)], rules=rules)
    shifts = [Shift(staff_id="a", day=0, start=16, end=24), Shift(staff_id="a", day=1, start=6, end=12)]
    found = _rules_of(check_rules(req, shifts))
    assert "min_rest" in found  # only 6h between midnight and 6am
    assert "max_hours" in found  # 7.5 + 6 > 10


def test_budget_warning():
    req = _cafe(labor_budget=1000)
    result = build_schedule(req)
    assert "labor_budget" in _rules_of(result.violations)


def test_preferences_are_mostly_respected():
    req = _cafe()
    result = build_schedule(req)
    staff = {s.id: s for s in req.staff}
    with_prefs = [sh for sh in result.shifts if staff[sh.staff_id].preferred]
    met = sum(staff[sh.staff_id].prefers(sh.day, sh.start, sh.end) for sh in with_prefs)
    assert with_prefs and met / len(with_prefs) >= 0.75


def test_sick_call_resolve_changes_few_shifts():
    req = _cafe()
    first = build_schedule(req)
    # Someone working Saturday calls in sick: remove their Saturday availability.
    sick = next(sh for sh in first.shifts if sh.day == 5)
    staff = []
    for s in req.staff:
        if s.id == sick.staff_id:
            s = s.model_copy(update={"availability": [a for a in s.availability if a.day != 5]})
        staff.append(s)
    resolve = req.model_copy(update={"staff": staff, "previous": first.shifts})
    second = build_schedule(resolve)

    assert second.status in ("OPTIMAL", "FEASIBLE")
    assert not any(sh.staff_id == sick.staff_id and sh.day == 5 for sh in second.shifts)
    # Only Saturday should need to change; other days stay as they were.
    others_before = {(s.staff_id, s.day, s.start, s.end) for s in first.shifts if s.day != 5}
    others_after = {(s.staff_id, s.day, s.start, s.end) for s in second.shifts if s.day != 5}
    assert len(others_before ^ others_after) <= 4
    assert second.changed_shifts is not None and second.changed_shifts <= 8


def test_infeasible_gives_hint():
    rules = Rules()
    cashier = Staff(id="c", name="Cass", skills={Skill.CASHIER}, hourly_wage=18,
                    availability=[Window(day=d, start=7, end=19) for d in range(7)])
    hours = rules.close_hour - rules.open_hour
    req = ScheduleRequest(staff=[cashier], demand=[[1] * hours for _ in range(7)], rules=rules)
    result = build_schedule(req)
    assert result.status == "INFEASIBLE"
    assert "barista" in result.explanations[0].lower()


def test_evaluate_manual_edit():
    req = _cafe()
    result = build_schedule(req)
    edited = result.shifts[1:]  # manager deletes a shift
    after = evaluate(req, edited)
    assert after.labor_cost < result.labor_cost
    assert after.understaffed_hours >= result.understaffed_hours
