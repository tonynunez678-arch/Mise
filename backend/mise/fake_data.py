"""Generate a realistic fake cafe (staff + demand) for development and tests."""

from __future__ import annotations

import random

from .models import Availability, Rules, ScheduleRequest, Skill, Staff, Window

FIRST_NAMES = [
    "Alex", "Sam", "Jordan", "Riley", "Casey", "Morgan", "Taylor",
    "Jamie", "Avery", "Quinn", "Drew", "Rowan", "Skyler", "Reese",
]


def fake_staff(n: int = 10, seed: int = 0, open_hour: int = 7, close_hour: int = 19) -> list[Staff]:
    rng = random.Random(seed)
    staff = []
    # The first few staff are core baristas, available all day on most days, so a
    # fake cafe can always keep a barista on every open hour.
    n_core = max(4, n // 2)
    for i in range(n):
        core = i < n_core
        skills = {Skill.CASHIER}
        if core or rng.random() < 0.3:
            skills.add(Skill.BARISTA)
        if rng.random() < 0.3:
            skills.add(Skill.KITCHEN)
        full_time = core or rng.random() < 0.4
        if core:
            days = sorted(rng.sample(range(7), k=6))
        elif full_time:
            days = range(7)
        else:
            days = rng.sample(range(7), k=rng.randint(3, 5))
        availability, preferred = [], []
        likes = rng.choice([None, "morning", "afternoon"])
        for d in days:
            pattern = "all" if core else rng.choice(["all", "morning", "afternoon"])
            start, end = {"all": (open_hour, close_hour), "morning": (open_hour, 14), "afternoon": (12, close_hour)}[pattern]
            availability.append(Availability(day=d, start=start, end=end))
            if likes == "morning" and start < 14:
                preferred.append(Window(day=d, start=start, end=min(end, 15)))
            elif likes == "afternoon" and end > 12:
                preferred.append(Window(day=d, start=max(start, 11), end=end))
        staff.append(
            Staff(
                id=f"s{i + 1}",
                name=FIRST_NAMES[i % len(FIRST_NAMES)],
                skills=skills,
                hourly_wage=round(rng.uniform(16, 22), 2),
                max_hours_per_week=40 if full_time else rng.choice([16, 20, 24]),
                availability=availability,
                preferred=preferred,
            )
        )
    return staff


def fake_demand(rules: Rules | None = None) -> list[list[int]]:
    """Staff needed per open hour: morning and lunch peaks, busier weekends."""
    rules = rules or Rules()
    demand = []
    for d in range(7):
        weekend = d >= 5
        day = []
        for h in range(rules.open_hour, rules.close_hour):
            if 7 <= h < 10:
                need = 3
            elif 11 <= h < 14:
                need = 3
            else:
                need = 2
            if weekend and 8 <= h < 14:
                need += 1
            day.append(need)
        demand.append(day)
    return demand


def fake_request(n_staff: int = 10, seed: int = 0) -> ScheduleRequest:
    rules = Rules()
    return ScheduleRequest(staff=fake_staff(n_staff, seed), demand=fake_demand(rules), rules=rules)
