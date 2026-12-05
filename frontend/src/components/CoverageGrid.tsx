import { useState } from "react";
import type { ScheduleRequest } from "../types";
import { DAYS, fmtHour } from "../time";

interface Props {
  request: ScheduleRequest;
  coverage: number[][];
  /** Staff actually needed (from real sales), for past weeks. */
  actual?: number[][] | null;
}

type Mode = "forecast" | "actual";

/** Scheduled vs. needed, hour by hour, against the forecast or (past weeks) actual sales. */
export default function CoverageGrid({ request, coverage, actual }: Props) {
  const [mode, setMode] = useState<Mode>("forecast");
  const { open_hour, close_hour } = request.rules;
  const hours = Array.from({ length: close_hour - open_hour }, (_, i) => open_hour + i);
  if (!coverage.length) return null;

  const useActual = mode === "actual" && actual != null;
  const needed = useActual ? actual : request.demand;

  let short = 0;
  let extra = 0;
  coverage.forEach((row, d) =>
    row.forEach((have, i) => {
      short += Math.max(needed[d][i] - have, 0);
      extra += Math.max(have - needed[d][i], 0);
    }),
  );

  return (
    <div className="card">
      <div className="card-head">
        <h2>Coverage vs. {useActual ? "actual sales" : "forecast"}</h2>
        <div className="legend">
          <span><i className="sw ok" /> on target</span>
          <span><i className="sw under" /> short</span>
          <span><i className="sw over" /> extra</span>
        </div>
      </div>
      {actual != null && (
        <div className="compare-row">
          <div className="segmented" role="group" aria-label="Compare schedule with">
            <button type="button" className={mode === "forecast" ? "on" : ""} aria-pressed={mode === "forecast"}
                    onClick={() => setMode("forecast")}>Forecast</button>
            <button type="button" className={mode === "actual" ? "on" : ""} aria-pressed={mode === "actual"}
                    onClick={() => setMode("actual")}>What actually happened</button>
          </div>
          <span className="muted small">
            {useActual
              ? `Against real sales this schedule was short ${short} and over ${extra} staff-hours.`
              : "This is a past week, so you can check the schedule against real sales."}
          </span>
        </div>
      )}
      <div className="coverage-scroll">
        <table className="coverage">
          <thead>
            <tr>
              <th />
              {hours.map((h) => (
                <th key={h} scope="col">{fmtHour(h)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {DAYS.map((day, d) => (
              <tr key={day}>
                <th scope="row">{day}</th>
                {hours.map((h, i) => {
                  const have = coverage[d][i];
                  const need = needed[d][i];
                  const orders = request.forecast_orders?.[d][i];
                  const cls = have < need ? "under" : have > need ? "over" : "ok";
                  const title =
                    `${day} ${fmtHour(h)}: ${have} scheduled, ${need} needed` +
                    (useActual ? " (actual sales)" : orders !== undefined ? ` (forecast ${Math.round(orders)} orders)` : "");
                  return (
                    <td key={h} className={cls} title={title}>
                      {have}/{need}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
