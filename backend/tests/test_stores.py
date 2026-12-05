"""Stores added by hand: staffing entered per hour instead of forecast."""

from datetime import date, timedelta


def _new_store(client, **overrides):
    body = {"name": "Brooklyn Test", "open_hour": 7, "close_hour": 17, "sample_team": True, **overrides}
    return client.post("/api/stores", json=body)


def test_create_store_with_sample_team_and_schedule(client):
    res = _new_store(client)
    assert res.status_code == 201, res.text
    store = res.json()
    assert store["demand_mode"] == "manual" and store["staff_count"] == 12
    assert store["manual_demand"] == [[2] * 10 for _ in range(7)]

    # Weeks are real upcoming Mondays, starting this week.
    weeks = client.get(f"/api/stores/{store['id']}/weeks").json()
    monday = date.today() - timedelta(days=date.today().weekday())
    assert weeks[0]["week_start"] == monday.isoformat() and len(weeks) == 8
    assert not any(w["has_actuals"] for w in weeks)

    fc = client.get(f"/api/stores/{store['id']}/forecast").json()
    assert fc["orders"] is None and fc["staff_needed"] == store["manual_demand"]
    assert fc["week_start"] == weeks[1]["week_start"]  # defaults to next week

    req = client.get(f"/api/stores/{store['id']}/request", params={"week_start": weeks[1]["week_start"]}).json()
    assert req["demand"] == store["manual_demand"] and req["forecast_orders"] is None
    result = client.post("/api/schedule", json=req).json()
    assert result["status"] in ("OPTIMAL", "FEASIBLE")

    saved = client.post("/api/schedules", json={
        "store_id": store["id"], "week_start": weeks[1]["week_start"], "name": "First week",
        "shifts": result["shifts"], "status": "published",
    })
    assert saved.status_code == 201, saved.text

    # Deleting the store removes its team and schedules too.
    assert client.delete(f"/api/stores/{store['id']}").status_code == 204
    assert client.get(f"/api/stores/{store['id']}/staff").status_code == 404
    assert client.get(f"/api/schedules/{saved.json()['id']}").status_code == 404


def test_edit_staffing_and_hours(client):
    store = _new_store(client, name="Hours Test", sample_team=False).json()
    assert store["staff_count"] == 0

    busy = [[1, 3, 3, 2, 2, 3, 3, 2, 1, 1] for _ in range(7)]
    updated = client.put(f"/api/stores/{store['id']}", json={"demand": busy}).json()
    assert updated["manual_demand"] == busy

    # Opening an hour later and closing an hour later keeps the shared hours.
    moved = client.put(f"/api/stores/{store['id']}", json={"open_hour": 8, "close_hour": 18}).json()
    assert moved["manual_demand"][0] == [3, 3, 2, 2, 3, 3, 2, 1, 1, 1]

    assert client.put(f"/api/stores/{store['id']}", json={"demand": [[1] * 3] * 7}).status_code == 422
    assert client.put(f"/api/stores/{store['id']}", json={"demand": [[99] * 10] * 7}).status_code == 422
    assert client.put(f"/api/stores/{store['id']}", json={"open_hour": 16, "close_hour": 18}).status_code == 422
    client.delete(f"/api/stores/{store['id']}")


def test_store_validation(client, stores):
    assert _new_store(client, name="  ").status_code == 422
    assert _new_store(client, name="Astoria").status_code == 422  # name taken
    assert _new_store(client, name="Late", open_hour=18, close_hour=10).status_code == 422
    # Dataset stores keep their forecast and can't be deleted.
    astoria = stores["Astoria"]["id"]
    assert client.put(f"/api/stores/{astoria}", json={"demand": [[1] * 13] * 7}).status_code == 422
    assert client.delete(f"/api/stores/{astoria}").status_code == 422


def test_dataset_stores_still_forecast(client, stores):
    s = next(x for x in client.get("/api/stores").json() if x["name"] == "Astoria")
    assert s["demand_mode"] == "forecast" and s["manual_demand"] is None
    assert client.get(f"/api/stores/{s['id']}/forecast").json()["orders"] is not None
