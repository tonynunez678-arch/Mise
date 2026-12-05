import type { ScheduleRequest, ScheduleResult } from "../types";
import { money } from "../time";

interface Props {
  request: ScheduleRequest;
  result: ScheduleResult;
  colors: Record<string, string>;
  edited: boolean;
}

export default function Sidebar({ request, result, colors, edited }: Props) {
  const errors = result.violations.filter((v) => v.severity === "error");
  const warnings = result.violations.filter((v) => v.severity === "warning");
  const shiftsBy = (id: string) => result.shifts.filter((s) => s.staff_id === id).length;

  return (
    <>
      <div className="card">
        <div className="card-head">
          <h2>{edited ? "Your edited schedule" : "Schedule summary"}</h2>
          {!edited && result.solve_time_s > 0 && (
            <span className="muted small">solved in {result.solve_time_s.toFixed(2)}s</span>
          )}
        </div>
        <div className="stats">
          <Stat label="Labor cost" value={money(result.labor_cost)} />
          {result.labor_pct_of_sales != null ? (
            <Stat label="Of forecast sales" value={`${(result.labor_pct_of_sales * 100).toFixed(1)}%`} />
          ) : (
            <Stat label="Staff-hours" value={String(Object.values(result.hours_by_staff).reduce((a, b) => a + b, 0))} />
          )}
          <Stat label="Short staff-hours" value={String(result.understaffed_hours)} tone={result.understaffed_hours ? "bad" : "good"} />
          <Stat label="Extra staff-hours" value={String(result.overstaffed_hours)} />
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Rule check</h2>
          <span className={`badge ${errors.length ? "bad" : "good"}`}>
            {errors.length ? `${errors.length} broken` : "All hard rules hold"}
          </span>
        </div>
        {errors.length + warnings.length === 0 ? (
          <p className="muted small">No problems found.</p>
        ) : (
          <ul className="issues">
            {errors.map((v, i) => (
              <li key={`e${i}`} className="issue error">{v.message}</li>
            ))}
            {warnings.map((v, i) => (
              <li key={`w${i}`} className="issue warning">{v.message}</li>
            ))}
          </ul>
        )}
      </div>

      {result.explanations.length > 0 && (
        <div className="card">
          <h2>Why it looks like this</h2>
          <ul className="explain">
            {result.explanations.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="card">
        <div className="card-head">
          <h2>Hours per person</h2>
          <span className="muted small">★ trained barista</span>
        </div>
        <ul className="people">
          {request.staff.map((s) => {
            const h = result.hours_by_staff[s.id] ?? 0;
            const pct = Math.min(100, (h / Math.max(s.max_hours_per_week, 1)) * 100);
            const over = h > s.max_hours_per_week;
            return (
              <li key={s.id}>
                <span className="dot" style={{ background: colors[s.id] }} />
                <span className="pname">
                  {s.name}
                  {s.skills.includes("barista") && <span className="star" title="Trained barista">★</span>}
                </span>
                <span className="bar" aria-hidden>
                  <span className={over ? "fill over" : "fill"} style={{ width: `${pct}%` }} />
                </span>
                <span className={`hrs ${over ? "bad-text" : ""}`}>
                  {h}/{s.max_hours_per_week}h · {shiftsBy(s.id)} shift{shiftsBy(s.id) === 1 ? "" : "s"}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "good" | "bad" }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className={`stat-value ${tone ?? ""}`}>{value}</span>
    </div>
  );
}
