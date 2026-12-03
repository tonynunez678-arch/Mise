import type { ScheduleRequest } from "../types";
import { DAYS, fmtHour } from "../time";

interface Props {
  request: ScheduleRequest;
  coverage: number[][];
}

/** Scheduled vs. needed, hour by hour. */
export default function CoverageGrid({ request, coverage }: Props) {
  const { open_hour, close_hour } = request.rules;
  const hours = Array.from({ length: close_hour - open_hour }, (_, i) => open_hour + i);
  if (!coverage.length) return null;

  return (
    <div className="card">
      <div className="card-head">
        <h2>Coverage vs. forecast</h2>
        <div className="legend">
          <span><i className="sw ok" /> on target</span>
          <span><i className="sw under" /> short</span>
          <span><i className="sw over" /> extra</span>
        </div>
      </div>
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
                  const need = request.demand[d][i];
                  const orders = request.forecast_orders?.[d][i];
                  const cls = have < need ? "under" : have > need ? "over" : "ok";
                  const title =
                    `${day} ${fmtHour(h)}: ${have} scheduled, ${need} needed` +
                    (orders !== undefined ? ` (forecast ${Math.round(orders)} orders)` : "");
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
