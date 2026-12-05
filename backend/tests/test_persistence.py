"""Staff and saved-schedule endpoints, backed by the database."""


def _new_person(client, store_id, **overrides):
    body = {
        "name": "Test Barista",
        "skills": ["barista", "cashier"],
        "hourly_wage": 19.5,
        "max_hours_per_week": 30,
        "availability": [{"day": d, "start": 8, "end": 16} for d in range(5)],
        "preferred": [],
        **overrides,
    }
    return client.post(f"/api/stores/{store_id}/staff", json=body)


def test_seeded_stores_have_staff(client, stores):
    for s in stores.values():
        assert s["staff_count"] == 12
        staff = client.get(f"/api/stores/{s['id']}/staff").json()
        assert any("barista" in p["skills"] for p in staff)


def test_staff_crud(client, stores):
    sid = stores["Astoria"]["id"]
    before = client.get(f"/api/stores/{sid}/staff").json()

    res = _new_person(client, sid)
    assert res.status_code == 201, res.text
    person = res.json()
    assert person["store_id"] == sid and person["active"]

    person["hourly_wage"] = 21
    person["availability"] = [{"day": 5, "start": 9, "end": 15}]
    updated = client.put(f"/api/staff/{person['id']}", json=person).json()
    assert updated["hourly_wage"] == 21
    assert updated["availability"] == [{"day": 5, "start": 9, "end": 15}]

    assert client.delete(f"/api/staff/{person['id']}").status_code == 204
    after = client.get(f"/api/stores/{sid}/staff").json()
    assert [p["id"] for p in after] == [p["id"] for p in before]
    # Still visible to saved schedules.
    everyone = client.get(f"/api/stores/{sid}/staff", params={"include_inactive": True}).json()
    assert person["id"] in {p["id"] for p in everyone}


def test_staff_validation(client, stores):
    sid = stores["Astoria"]["id"]
    assert _new_person(client, sid, name="  ").status_code == 422
    assert _new_person(client, sid, hourly_wage=-3).status_code == 422
    # Astoria opens 7-20; a 5am window is outside opening hours.
    assert _new_person(client, sid, availability=[{"day": 0, "start": 5, "end": 9}]).status_code == 422
    assert client.put("/api/staff/nope", json={"name": "x", "hourly_wage": 10}).status_code == 404


def test_save_load_update_delete_schedule(client, stores):
    sid = stores["Hell's Kitchen"]["id"]
    req = client.get(f"/api/stores/{sid}/request").json()
    result = client.post("/api/schedule", json=req).json()

    body = {"store_id": sid, "week_start": "2023-06-26", "name": "Week 26 draft", "shifts": result["shifts"]}
    saved = client.post("/api/schedules", json=body)
    assert saved.status_code == 201, saved.text
    saved = saved.json()
    assert saved["shift_count"] == len(result["shifts"])
    assert saved["labor_cost"] == round(result["labor_cost"], 2)

    listed = client.get(f"/api/stores/{sid}/schedules").json()
    assert saved["id"] in {s["id"] for s in listed}

    loaded = client.get(f"/api/schedules/{saved['id']}").json()
    key = lambda s: (s["staff_id"], s["day"], s["start"], s["end"])  # noqa: E731
    assert sorted(map(key, loaded["shifts"])) == sorted(map(key, result["shifts"]))

    # Edit: drop one shift and rename.
    edited = client.put(f"/api/schedules/{saved['id']}",
                        json={"name": "Week 26 v2", "shifts": loaded["shifts"][1:]}).json()
    assert edited["name"] == "Week 26 v2"
    assert edited["shift_count"] == saved["shift_count"] - 1
    assert edited["labor_cost"] < saved["labor_cost"]

    assert client.delete(f"/api/schedules/{saved['id']}").status_code == 204
    assert client.get(f"/api/schedules/{saved['id']}").status_code == 404


def test_publish_requires_valid_schedule(client, stores):
    sid = stores["Lower Manhattan"]["id"]
    req = client.get(f"/api/stores/{sid}/request").json()
    result = client.post("/api/schedule", json=req).json()
    body = {"store_id": sid, "week_start": "2023-06-26", "name": "Bad", "shifts": result["shifts"],
            "status": "published"}

    # A schedule with a broken rule can be saved as a draft but not published.
    bad = [{**result["shifts"][0], "start": 1, "end": 5}, *result["shifts"][1:]]
    res = client.post("/api/schedules", json={**body, "shifts": bad})
    assert res.status_code == 422
    assert any(v["rule"] == "opening_hours" for v in res.json()["violations"])
    assert client.post("/api/schedules", json={**body, "shifts": bad, "status": "draft"}).status_code == 201

    ok = client.post("/api/schedules", json=body)
    assert ok.status_code == 201, ok.text
    assert ok.json()["status"] == "published"


def test_schedule_rejects_other_stores_staff(client, stores):
    a, b = stores["Astoria"]["id"], stores["Hell's Kitchen"]["id"]
    other = client.get(f"/api/stores/{b}/staff").json()[0]
    shift = {"staff_id": other["id"], "day": 0, "start": 8, "end": 12}
    res = client.post("/api/schedules", json={"store_id": a, "week_start": "2023-06-26", "name": "x", "shifts": [shift]})
    assert res.status_code == 422


def test_week_start_must_be_monday(client, stores):
    sid = stores["Astoria"]["id"]
    res = client.post("/api/schedules", json={"store_id": sid, "week_start": "2023-06-27", "name": "x", "shifts": []})
    assert res.status_code == 422


def test_migrations_are_idempotent():
    from mise.db import migrate

    migrate()
    migrate()
