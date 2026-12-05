"""Staff self-service and shift swaps."""

import pytest

WEEK = "2023-07-03"  # later than other tests' schedules, so it's the store's current one


@pytest.fixture(scope="module")
def published(client, stores):
    """Publish a fresh Astoria schedule and return (store_id, schedule)."""
    sid = stores["Astoria"]["id"]
    req = client.get(f"/api/stores/{sid}/request").json()
    result = client.post("/api/schedule", json=req).json()
    res = client.post("/api/schedules", json={
        "store_id": sid, "week_start": WEEK, "name": "Swap test week", "shifts": result["shifts"],
        "status": "published",
    })
    assert res.status_code == 201, res.text
    return sid, res.json()


def _current(client, schedule_id):
    return client.get(f"/api/schedules/{schedule_id}").json()


def _a_shift_with_candidates(client, schedule):
    """Find someone's shift that at least one coworker could take, and one that nobody else could."""
    for sh in schedule["shifts"]:
        q = {"day": sh["day"], "start": sh["start"], "end": sh["end"]}
        cands = client.get(f"/api/staff/{sh['staff_id']}/swap-candidates", params=q).json()
        if cands:
            return sh, cands
    pytest.fail("no swappable shift found")


def test_my_shifts(client, published):
    sid, sched = published
    person = sched["shifts"][0]["staff_id"]
    mine = client.get(f"/api/staff/{person}/shifts").json()
    assert mine["schedule"]["id"] == sched["id"]
    assert mine["shifts"] and all(s["staff_id"] == person for s in mine["shifts"])
    assert mine["hours"] == sum(s["paid_hours"] for s in mine["shifts"])


def test_staff_can_update_own_availability(client, published):
    sid, _ = published
    person = client.get(f"/api/stores/{sid}/staff").json()[-1]
    res = client.put(f"/api/staff/{person['id']}/availability",
                     json={"availability": [{"day": 1, "start": 9, "end": 17}], "preferred": [{"day": 1, "start": 9, "end": 13}]})
    assert res.status_code == 200, res.text
    assert res.json()["availability"] == [{"day": 1, "start": 9, "end": 17}]
    assert res.json()["name"] == person["name"]  # nothing else changed


def test_direct_swap_approved_updates_schedule(client, published):
    sid, sched = published
    shift, cands = _a_shift_with_candidates(client, _current(client, sched["id"]))
    to = cands[0]["staff_id"]

    res = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"], "to_staff_id": to, "note": "dentist"})
    assert res.status_code == 201, res.text
    swap = res.json()
    assert swap["status"] == "pending" and swap["to_staff_id"] == to

    # Same shift can't be requested twice while active.
    dup = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"]})
    assert dup.status_code == 409

    pending = client.get(f"/api/stores/{sid}/swaps", params={"status": "pending"}).json()
    assert swap["id"] in {s["id"] for s in pending}

    approved = client.post(f"/api/swaps/{swap['id']}/approve", json={"note": "ok"}).json()
    assert approved["status"] == "approved"

    after = _current(client, sched["id"])
    key = (shift["day"], shift["start"], shift["end"])
    assert any((s["staff_id"], s["day"], s["start"], s["end"]) == (to, *key) for s in after["shifts"])
    assert not any((s["staff_id"], s["day"], s["start"], s["end"]) == (shift["staff_id"], *key) for s in after["shifts"])
    # Still a legal published schedule.
    assert after["status"] == "published"

    assert client.post(f"/api/swaps/{swap['id']}/approve").status_code == 409


def test_swap_to_ineligible_coworker_is_rejected(client, published):
    sid, sched = published
    current = _current(client, sched["id"])
    shift = current["shifts"][0]
    q = {"day": shift["day"], "start": shift["start"], "end": shift["end"]}
    ok = {c["staff_id"] for c in client.get(f"/api/staff/{shift['staff_id']}/swap-candidates", params=q).json()}
    staff = client.get(f"/api/stores/{sid}/staff").json()
    bad = next((p["id"] for p in staff if p["id"] not in ok and p["id"] != shift["staff_id"]), None)
    if bad is None:
        pytest.skip("everyone could take this shift")
    res = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"], "to_staff_id": bad})
    assert res.status_code == 422
    assert res.json()["violations"]


def test_open_offer_take_decline_and_cancel(client, published):
    sid, sched = published
    shift, cands = _a_shift_with_candidates(client, _current(client, sched["id"]))
    offer = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"]}).json()
    assert offer["status"] == "open" and offer["to_staff_id"] is None

    # Coworkers see open offers.
    visible = client.get(f"/api/stores/{sid}/swaps", params={"staff_id": cands[0]["staff_id"]}).json()
    assert offer["id"] in {s["id"] for s in visible}

    # The requester can't take their own shift.
    assert client.post(f"/api/swaps/{offer['id']}/take", json={"staff_id": shift["staff_id"]}).status_code == 422

    taken = client.post(f"/api/swaps/{offer['id']}/take", json={"staff_id": cands[0]["staff_id"]}).json()
    assert taken["status"] == "pending" and taken["to_name"] == cands[0]["name"]

    declined = client.post(f"/api/swaps/{offer['id']}/decline", json={"note": "need you that day"}).json()
    assert declined["status"] == "declined" and declined["decision_note"] == "need you that day"

    # A new offer can be cancelled, but only by the requester.
    again = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"]}).json()
    assert client.post(f"/api/swaps/{again['id']}/cancel", json={"staff_id": cands[0]["staff_id"]}).status_code == 422
    cancelled = client.post(f"/api/swaps/{again['id']}/cancel", json={"staff_id": shift["staff_id"]}).json()
    assert cancelled["status"] == "cancelled"


def test_approve_fails_if_schedule_changed(client, published):
    sid, sched = published
    current = _current(client, sched["id"])
    shift, cands = _a_shift_with_candidates(client, current)
    swap = client.post("/api/swaps", json={**shift, "from_staff_id": shift["staff_id"],
                                           "to_staff_id": cands[0]["staff_id"]}).json()

    # Manager moves that shift by an hour (saved as a draft so rules don't block it).
    edited = [dict(s) for s in current["shifts"]]
    for s in edited:
        if (s["staff_id"], s["day"], s["start"], s["end"]) == (shift["staff_id"], shift["day"], shift["start"], shift["end"]):
            s["end"] -= 1 if s["end"] - s["start"] > 4 else -1
            break
    assert client.put(f"/api/schedules/{sched['id']}", json={"shifts": edited, "status": "draft"}).status_code == 200

    assert client.post(f"/api/swaps/{swap['id']}/approve").status_code == 409
    # Put it back so other tests see a published schedule.
    client.put(f"/api/schedules/{sched['id']}", json={"shifts": current["shifts"], "status": "published"})


def test_shift_not_in_schedule(client, published):
    sid, sched = published
    person = sched["shifts"][0]["staff_id"]
    res = client.get(f"/api/staff/{person}/swap-candidates", params={"day": 0, "start": 1, "end": 2})
    assert res.status_code == 404
