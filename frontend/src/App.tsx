import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import ScheduleCalendar from "./components/ScheduleCalendar";
import CoverageGrid from "./components/CoverageGrid";
import Sidebar from "./components/Sidebar";
import ShiftPanel from "./components/ShiftPanel";
import type { ScheduleRequest, ScheduleResult, Shift, Store } from "./types";

const STAFF_COLORS = [
  "#8a5a3b", "#4f7a65", "#5b6c9c", "#a0563f", "#7a6a2f", "#6b4e7f",
  "#3f7f86", "#9b4f6a", "#55703a", "#80614a", "#4a5d7a", "#8f6b2e",
];

export interface Selected {
  index: number;
  shift: Shift;
}

export default function App() {
  const [stores, setStores] = useState<Store[]>([]);
  const [store, setStore] = useState<string>("");
  const [nStaff, setNStaff] = useState(12);
  const [weekStart, setWeekStart] = useState("2023-06-26");
  const [request, setRequest] = useState<ScheduleRequest | null>(null);
  const [solved, setSolved] = useState<ScheduleResult | null>(null);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [evaluation, setEvaluation] = useState<ScheduleResult | null>(null);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [busy, setBusy] = useState<string | null>("Loading stores…");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const colors = useMemo(() => {
    const map: Record<string, string> = {};
    request?.staff.forEach((s, i) => (map[s.id] = STAFF_COLORS[i % STAFF_COLORS.length]));
    return map;
  }, [request]);

  const run = useCallback(async <T,>(label: string, fn: () => Promise<T>) => {
    setBusy(label);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return undefined;
    } finally {
      setBusy(null);
    }
  }, []);

  const build = useCallback(
    async (storeName: string, staffCount: number) => {
      setNotice(null);
      setSelected(null);
      await run("Forecasting demand and building the schedule…", async () => {
        const [fc, req] = await Promise.all([
          api.forecast(storeName),
          api.demoRequest(storeName, staffCount),
        ]);
        const res = await api.schedule(req);
        setWeekStart(fc.week_start);
        setRequest(req);
        setSolved(res);
        setShifts(res.shifts);
        setEvaluation(res);
      });
    },
    [run],
  );

  useEffect(() => {
    run("Loading stores…", api.stores).then((s) => {
      if (!s?.length) return;
      setStores(s);
      setStore(s[0].name);
      build(s[0].name, nStaff);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const updateShifts = useCallback(
    async (next: Shift[]) => {
      if (!request) return;
      setShifts(next);
      setNotice(null);
      const res = await run("Checking rules…", () => api.evaluate(request, next));
      if (res) setEvaluation(res);
    },
    [request, run],
  );

  const removeShift = (index: number) => {
    setSelected(null);
    updateShifts(shifts.filter((_, i) => i !== index));
  };

  const callInSick = async (shift: Shift) => {
    if (!request) return;
    setSelected(null);
    const staff = request.staff.map((s) =>
      s.id === shift.staff_id
        ? { ...s, availability: s.availability.filter((a) => a.day !== shift.day) }
        : s,
    );
    const next: ScheduleRequest = { ...request, staff, previous: shifts };
    const res = await run("Re-solving around the sick call…", () => api.schedule(next));
    if (!res) return;
    const name = request.staff.find((s) => s.id === shift.staff_id)?.name ?? shift.staff_id;
    setRequest({ ...next, previous: null });
    setSolved(res);
    setShifts(res.shifts);
    setEvaluation(res);
    setNotice(
      res.status === "INFEASIBLE"
        ? `Couldn't cover ${name}'s shift without breaking a hard rule.`
        : `${name} is out. Re-solved in ${res.solve_time_s.toFixed(2)}s, changing ${res.changed_shifts ?? 0} shift(s).`,
    );
  };

  const reset = () => {
    if (!solved) return;
    setSelected(null);
    setShifts(solved.shifts);
    setEvaluation(solved);
    setNotice(null);
  };

  const edited = solved !== null && JSON.stringify(shifts) !== JSON.stringify(solved.shifts);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">Mise</span>
          <span className="tagline">Everything in its place. Everyone on time.</span>
        </div>
        <form
          className="controls"
          onSubmit={(e) => {
            e.preventDefault();
            build(store, nStaff);
          }}
        >
          <label>
            Store
            <select value={store} onChange={(e) => setStore(e.target.value)} disabled={!stores.length}>
              {stores.map((s) => (
                <option key={s.name} value={s.name}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Staff
            <input
              type="number"
              min={4}
              max={20}
              value={nStaff}
              onChange={(e) => setNStaff(Number(e.target.value))}
            />
          </label>
          <button type="submit" className="primary" disabled={!store || busy !== null}>
            Build schedule
          </button>
          <button type="button" onClick={reset} disabled={!edited || busy !== null}>
            Undo edits
          </button>
        </form>
      </header>

      <div className="status-row" aria-live="polite">
        {busy && <span className="pill busy">{busy}</span>}
        {error && <span className="pill error">{error}</span>}
        {notice && <span className="pill ok">{notice}</span>}
        {!busy && !error && !notice && request && (
          <span className="hint">
            Week of {weekStart} · drag or resize a shift to edit it, click one for more options
          </span>
        )}
      </div>

      <main className="layout">
        <section className="main-col">
          {request && (
            <ScheduleCalendar
              request={request}
              shifts={shifts}
              weekStart={weekStart}
              colors={colors}
              violations={evaluation?.violations ?? []}
              onChange={updateShifts}
              onSelect={setSelected}
            />
          )}
          {request && evaluation && (
            <CoverageGrid request={request} coverage={evaluation.coverage} />
          )}
        </section>
        <aside className="side-col">
          {selected && request && (
            <ShiftPanel
              selected={selected}
              request={request}
              onClose={() => setSelected(null)}
              onRemove={() => removeShift(selected.index)}
              onSick={() => callInSick(selected.shift)}
            />
          )}
          {request && evaluation && (
            <Sidebar request={request} result={evaluation} colors={colors} edited={edited} />
          )}
        </aside>
      </main>
    </div>
  );
}
