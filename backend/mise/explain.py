"""Plain-English explanations of why a schedule looks the way it does."""

from __future__ import annotations

from .evaluate import _blocks, fmt_range
from .models import WEEKEND, ScheduleRequest, ScheduleResult


def explain(req: ScheduleRequest, result: ScheduleResult, max_detail: int = 7) -> list[str]:
    """Short reasons for peaks and gaps (capped at `max_detail` each), then summary lines."""
    rules = req.rules
    hours = list(rules.open_hours)
    staff = {s.id: s for s in req.staff}
    lines: list[str] = []
    if not result.shifts:
        return lines

    lowest = min(min(day) for day in req.demand)

    # 1. Peaks: where extra people were added and why.
    peaks: list[str] = []
    for d in range(7):
        peak = max(req.demand[d])
        if peak <= lowest:
            continue
        peak_hours = [h for i, h in enumerate(hours) if req.demand[d][i] == peak]
        blocks = _blocks(peak_hours)
        idx = [h - rules.open_hour for h in peak_hours]
        have = min(result.coverage[d][i] for i in idx)
        when = " and ".join(
            fmt_range(d, s, e) if n == 0 else fmt_range(d, s, e).split(" ", 1)[1]
            for n, (s, e) in enumerate(blocks)
        )
        reason = f"peak need of {peak}"
        if req.forecast_orders is not None:
            orders = max(req.forecast_orders[d][i] for i in idx)
            reason = f"forecast up to {orders:.0f} orders/hr = {peak} staff"
        peaks.append(f"{have} on shift {when}: {reason}")
    lines += peaks[:max_detail]

    # 2. Gaps the solver couldn't fill.
    short_lines: list[str] = []
    for d in range(7):
        short = [g.hour for g in result.gaps if g.day == d]
        for start, end in _blocks(short):
            short_lines.append(
                f"Short-staffed {fmt_range(d, start, end)}: not enough available staff within the hour limits"
            )

    lines += short_lines[:max_detail]
    if len(short_lines) > max_detail:
        lines.append(f"...and {len(short_lines) - max_detail} more short-staffed periods")

    # 3. Fairness.
    weekend = {sid: 0 for sid in staff}
    closing = {sid: 0 for sid in staff}
    for sh in result.shifts:
        if sh.day in WEEKEND:
            weekend[sh.staff_id] += 1
        if sh.end == rules.close_hour:
            closing[sh.staff_id] += 1
    if any(weekend.values()):
        lines.append(f"Weekend shifts spread across {sum(1 for v in weekend.values() if v)} people "
                     f"(at most {max(weekend.values())} each)")
    if any(closing.values()):
        lines.append(f"Closing shifts spread across {sum(1 for v in closing.values() if v)} people "
                     f"(at most {max(closing.values())} each)")

    # 4. Preferences.
    with_prefs = [sh for sh in result.shifts if staff[sh.staff_id].preferred]
    if with_prefs:
        met = sum(staff[sh.staff_id].prefers(sh.day, sh.start, sh.end) for sh in with_prefs)
        lines.append(f"{met} of {len(with_prefs)} shifts for staff with preferences match those preferences")

    # 5. Cost.
    cost = f"Labor cost ${result.labor_cost:,.0f}"
    if result.labor_pct_of_sales is not None:
        cost += f" = {result.labor_pct_of_sales:.1%} of forecast sales"
    if rules.labor_budget is not None:
        cost += f" (budget ${rules.labor_budget:,.0f})"
    lines.append(cost)

    if result.changed_shifts is not None:
        lines.append(f"Re-solve changed {result.changed_shifts} shift(s) from the previous schedule")
    return lines
