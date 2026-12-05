import type { Selected } from "../pages/SchedulePage";
import type { ScheduleRequest } from "../types";
import { DAYS, fmtHour } from "../time";

interface Props {
  selected: Selected;
  request: ScheduleRequest;
  onClose: () => void;
  onRemove: () => void;
  onSick: () => void;
}

export default function ShiftPanel({ selected, request, onClose, onRemove, onSick }: Props) {
  const { shift } = selected;
  const person = request.staff.find((s) => s.id === shift.staff_id);
  const avail = person?.availability.filter((a) => a.day === shift.day) ?? [];

  return (
    <div className="card shift-panel">
      <div className="card-head">
        <h2>
          {person?.name ?? shift.staff_id} · {DAYS[shift.day]} {fmtHour(shift.start)}–{fmtHour(shift.end)}
        </h2>
        <button className="icon" onClick={onClose} aria-label="Close">×</button>
      </div>
      <p className="muted small">
        {person?.skills.join(", ")} · ${person?.hourly_wage.toFixed(2)}/h · max {person?.max_hours_per_week}h/week
        <br />
        Available {DAYS[shift.day]}:{" "}
        {avail.length ? avail.map((a) => `${fmtHour(a.start)}–${fmtHour(a.end)}`).join(", ") : "not available"}
      </p>
      <div className="row">
        <button onClick={onSick} className="primary">Call in sick &amp; re-solve</button>
        <button onClick={onRemove}>Remove shift</button>
      </div>
      <p className="muted small">
        Re-solving keeps everyone else's shifts where possible and only fills the gap.
      </p>
    </div>
  );
}
