from mise.fake_data import fake_request
from mise.models import Availability, Rules, ScheduleRequest, Skill, Staff
from mise.solver import build_schedule


def _solve(n_staff=10, seed=0):
    req = fake_request(n_staff, seed)
    return req, build_schedule(req)


def test_solver_finds_schedule():
    _, result = _solve()
    assert result.status in ("OPTIMAL", "FEASIBLE")
    assert result.shifts


def test_hard_rules_hold():
    req, result = _solve()
    rules = req.rules
    staff = {s.id: s for s in req.staff}

    per_day = {}
    for sh in result.shifts:
        s = staff[sh.staff_id]
        assert s.is_available(sh.day, sh.start, sh.end), "worked outside availability"
        assert rules.min_shift_hours <= sh.end - sh.start <= rules.max_shift_hours
        key = (sh.staff_id, sh.day)
        assert key not in per_day, "two shifts in one day"
        per_day[key] = sh

    for sid, hours in result.hours_by_staff.items():
        assert hours <= staff[sid].max_hours_per_week

    for (sid, d), sh in per_day.items():
        nxt = per_day.get((sid, d + 1))
        if nxt:
            assert (24 - sh.end) + nxt.start >= rules.min_rest_hours

    for d in range(7):
        for h in range(rules.open_hour, rules.close_hour):
            assert any(
                sh.day == d and sh.start <= h < sh.end and Skill.BARISTA in staff[sh.staff_id].skills
                for sh in result.shifts
            ), f"no barista on day {d} at {h}:00"


def test_infeasible_without_barista():
    rules = Rules()
    cashier = Staff(
        id="c1", name="Cass", skills={Skill.CASHIER}, hourly_wage=18,
        availability=[Availability(day=d, start=7, end=19) for d in range(7)],
    )
    hours = rules.close_hour - rules.open_hour
    req = ScheduleRequest(staff=[cashier], demand=[[1] * hours for _ in range(7)], rules=rules)
    assert build_schedule(req).status == "INFEASIBLE"


def test_long_shift_has_unpaid_break():
    from mise.solver import paid_hours

    rules = Rules()
    assert paid_hours(7, 15, rules) == 7.5
    assert paid_hours(7, 11, rules) == 4.0


def test_api_roundtrip(client):
    req = client.get("/api/demo/request").json()
    res = client.post("/api/schedule", json=req)
    assert res.status_code == 200
    assert res.json()["status"] in ("OPTIMAL", "FEASIBLE")


def test_api_forecast_schedule_and_evaluate(client, stores):
    assert set(stores) == {"Astoria", "Hell's Kitchen", "Lower Manhattan"}
    astoria = stores["Astoria"]["id"]

    fc = client.get(f"/api/stores/{astoria}/forecast").json()
    assert fc["week_start"] == "2023-06-26"

    req = client.get(f"/api/stores/{astoria}/request").json()
    result = client.post("/api/schedule", json=req).json()
    assert result["status"] in ("OPTIMAL", "FEASIBLE")
    assert result["labor_pct_of_sales"] is not None

    # Manager drags a shift outside opening hours -> the evaluate endpoint flags it.
    shifts = result["shifts"]
    shifts[0] = {**shifts[0], "start": 1, "end": 5}
    checked = client.post("/api/evaluate", json={"request": req, "shifts": shifts}).json()
    assert any(v["rule"] == "opening_hours" for v in checked["violations"])


def test_api_weather_forecast(client, stores):
    sid = stores["Astoria"]["id"]
    plain = client.get(f"/api/stores/{sid}/forecast").json()
    wx = client.get(f"/api/stores/{sid}/forecast", params={"weather": True}).json()
    assert wx["week_start"] == plain["week_start"]
    assert wx["orders"] != plain["orders"]


def test_api_weeks_and_actuals(client, stores):
    sid = stores["Astoria"]["id"]
    weeks = client.get(f"/api/stores/{sid}/weeks").json()
    assert weeks[0]["week_start"] == "2023-02-13" and weeks[-1]["week_start"] == "2023-06-26"
    assert len(weeks) == 20
    assert weeks[0]["has_actuals"] and not weeks[-1]["has_actuals"]  # data ends on a Friday

    past = client.get(f"/api/stores/{sid}/forecast", params={"week_start": "2023-04-10"}).json()
    assert past["week_start"] == "2023-04-10"
    assert len(past["actual_orders"]) == 7 and past["actual_staff_needed"]
    assert past["actual_orders"] != past["orders"]

    req = client.get(f"/api/stores/{sid}/request", params={"week_start": "2023-04-10"}).json()
    assert client.post("/api/schedule", json=req).json()["status"] in ("OPTIMAL", "FEASIBLE")

    latest = client.get(f"/api/stores/{sid}/forecast").json()
    assert latest["actual_orders"] is None

    assert client.get(f"/api/stores/{sid}/forecast", params={"week_start": "2023-01-30"}).status_code == 400
    assert client.get(f"/api/stores/{sid}/forecast", params={"week_start": "2023-04-11"}).status_code == 400


def test_api_unknown_store(client):
    assert client.get("/api/stores/9999/forecast").status_code == 404
