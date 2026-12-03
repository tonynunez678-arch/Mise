"""Quick demo: python -m mise  -> solve a fake week and print it."""

from .fake_data import fake_request
from .models import DAYS
from .solver import build_schedule


def main() -> None:
    req = fake_request()
    names = {s.id: s.name for s in req.staff}
    result = build_schedule(req)
    print(f"Status: {result.status}  (solved in {result.solve_time_s}s)")
    for d, day in enumerate(DAYS):
        print(f"\n{day}")
        for s in (s for s in result.shifts if s.day == d):
            print(f"  {names[s.staff_id]:<8} {s.start:02d}:00-{s.end:02d}:00  ({s.paid_hours}h)")
    print("\nWhy it looks like this:")
    for line in result.explanations:
        print(f"  - {line}")
    print(f"\nLabor cost: ${result.labor_cost:,.2f}")
    print(f"Understaffed hours: {result.understaffed_hours}  Overstaffed hours: {result.overstaffed_hours}")


if __name__ == "__main__":
    main()
