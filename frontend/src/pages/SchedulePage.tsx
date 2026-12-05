import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api } from "../api";
import ScheduleCalendar from "../components/ScheduleCalendar";
import CoverageGrid from "../components/CoverageGrid";
import Sidebar from "../components/Sidebar";
import ShiftPanel from "../components/ShiftPanel";
import SwapInbox from "../components/SwapInbox";
import { staffColors } from "../colors";
import { weekLabel } from "../time";
import type {
  ScheduleRequest, ScheduleResult, ScheduleStatus, ScheduleSummary, Shift, Store, WeekOption,
} from "../types";

export interface Selected {
  index: number;
  shift: Shift;
}

interface Saved {
  id: number;
  status: ScheduleStatus;
  shifts: Shift[]; // as last saved, to detect unsaved changes
}

const sameShifts = (a: Shift[], b: Shift[]) => {
  const key = (s: Shift) => `${s.staff_id}|${s.day}|${s.start}|${s.end}`;
  return JSON.stringify(a.map(key).sort()) === JSON.stringify(b.map(key).sort());
};

export default function SchedulePage({ store }: { store: Store }) {
  const [weekStart, setWeekStart] = useState("");
  const [request, setRequest] = useState<ScheduleRequest | null>(null);
  const [baseline, setBaseline] = useState<ScheduleResult | null>(null); // last solve or load
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [evaluation, setEvaluation] = useState<ScheduleResult | null>(null);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState<Saved | null>(null);
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [weather, setWeather] = useState(false);
  const [weeks, setWeeks] = useState<WeekOption[]>([]);
  const [actual, setActual] = useState<number[][] | null>(null); // staff actually needed, past weeks only

  const colors = useMemo(() => staffColors(request?.staff ?? []), [request]);

  const run = useCallback(async <T,>(label: string, fn: () => Promise<T>) => {
    setBusy(label);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      if (e instanceof ApiError && e.violations.length) {
        setError(`${e.message}: ${e.violations.map((v) => v.message).join(" · ")}`);
      } else {
        setError(e instanceof Error ? e.message : String(e));
      }
      return undefined;
    } finally {
      setBusy(null);
    }
  }, []);

  const refreshList = useCallback(() => api.schedules(store.id).then(setSchedules).catch(() => {}), [store.id]);

  const buildNew = useCallback(async (week?: string) => {
    setNotice(null);
    setSelected(null);
    await run("Forecasting demand and building the schedule…", async () => {
      const [fc, req] = await Promise.all([
        api.forecast(store.id, week, weather),
        api.request(store.id, week, weather),
      ]);
      const res = await api.schedule(req);
      setWeekStart(fc.week_start);
      setActual(fc.actual_staff_needed);
      setRequest(req);
      setBaseline(res);
      setShifts(res.shifts);
      setEvaluation(res);
      setSaved(null);
      setName(`Week of ${weekLabel(fc.week_start)}`);
    });
  }, [run, store.id, weather]);

  // Load once per store. Changing the weather toggle applies on the next "Build new schedule",
  // so it never throws away unsaved edits.
  useEffect(() => {
    refreshList();
    api.weeks(store.id).then(setWeeks).catch(() => {});
    buildNew();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.id]);

  const openSaved = async (id: number) => {
    setNotice(null);
    setSelected(null);
    await run("Opening saved schedule…", async () => {
      const s = await api.savedSchedule(id);
      const [req, fc] = await Promise.all([
        api.request(store.id, s.week_start, weather),
        api.forecast(store.id, s.week_start, weather),
      ]);
      const res = await api.evaluate(req, s.shifts);
      setWeekStart(s.week_start);
      setActual(fc.actual_staff_needed);
      setRequest(req);
      setBaseline(res);
      setShifts(res.shifts);
      setEvaluation(res);
      setSaved({ id: s.id, status: s.status, shifts: s.shifts });
      setName(s.name);
    });
  };

  const save = async (status: ScheduleStatus) => {
    const result = await run(status === "published" ? "Publishing…" : "Saving…", () =>
      saved
        ? api.updateSchedule(saved.id, { name, shifts, status })
        : api.saveSchedule({ store_id: store.id, week_start: weekStart, name, shifts, status }),
    );
    if (!result) return;
    setSaved({ id: result.id, status: result.status, shifts: result.shifts });
    setNotice(status === "published" ? `Published "${result.name}". Staff can now see it.` : `Saved "${result.name}".`);
    refreshList();
  };

  const removeSaved = async () => {
    if (!saved || !window.confirm(`Delete "${name}"? This can't be undone.`)) return;
    const ok = await run("Deleting…", () => api.deleteSchedule(saved.id).then(() => true));
    if (!ok) return;
    setSaved(null);
    setNotice("Deleted. The schedule on screen is now unsaved.");
    refreshList();
  };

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
    const who = request.staff.find((s) => s.id === shift.staff_id)?.name ?? shift.staff_id;
    setRequest({ ...next, previous: null });
    setShifts(res.shifts);
    setEvaluation(res);
    setNotice(
      res.status === "INFEASIBLE"
        ? `Couldn't cover ${who}'s shift without breaking a hard rule.`
        : `${who} is out. Re-solved in ${res.solve_time_s.toFixed(2)}s, changing ${res.changed_shifts ?? 0} shift(s).`,
    );
  };

  const undo = () => {
    if (!baseline) return;
    setSelected(null);
    setShifts(baseline.shifts);
    setEvaluation(baseline);
    setNotice(null);
  };

  const edited = baseline !== null && !sameShifts(shifts, baseline.shifts);
  const unsaved = saved === null || !sameShifts(shifts, saved.shifts);
  const errors = evaluation?.violations.filter((v) => v.severity === "error").length ?? 0;

  return (
    <>
      <div className="toolbar card">
        <div className="toolbar-group">
          <label className="inline">
            <span className="sr-only">Week</span>
            <select
              value={weekStart}
              disabled={busy !== null || !weeks.length}
              onChange={(e) => {
                if (unsaved && edited && !window.confirm("Switch weeks? Your unsaved edits will be lost.")) return;
                buildNew(e.target.value);
              }}
            >
              {weeks.length === 0 && weekStart && <option value={weekStart}>{weekLabel(weekStart)}</option>}
              {(store.demand_mode === "manual" ? weeks : [...weeks].reverse()).map((w, i) => (
                <option key={w.week_start} value={w.week_start}>
                  {weekLabel(w.week_start)}
                  {store.demand_mode === "manual"
                    ? i === 0 ? " (this week)" : i === 1 ? " (next week)" : ""
                    : i === 0 ? " (latest)" : ""}
                </option>
              ))}
              {weekStart && weeks.length > 0 && !weeks.some((w) => w.week_start === weekStart) && (
                <option value={weekStart}>{weekLabel(weekStart)}</option>
              )}
            </select>
          </label>
          <button type="button" className="primary" onClick={() => buildNew(weekStart || undefined)} disabled={busy !== null}>
            Build new schedule
          </button>
          <button type="button" onClick={undo} disabled={!edited || busy !== null}>
            Undo edits
          </button>
          <label className="check" title="Add temperature and rain to the demand forecast. Applies when you build a new schedule.">
            <input type="checkbox" checked={weather} onChange={(e) => setWeather(e.target.checked)} disabled={busy !== null} />
            Weather-aware forecast
          </label>
        </div>
        <div className="toolbar-group grow">
          <label className="inline">
            <span className="sr-only">Schedule name</span>
            <input
              className="name-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Schedule name"
              maxLength={200}
            />
          </label>
          <span className={`badge ${saved?.status === "published" ? "good" : "neutral"}`}>
            {saved ? (saved.status === "published" ? "Published" : "Draft") : "Not saved"}
            {saved && unsaved ? " · unsaved changes" : ""}
          </span>
        </div>
        <div className="toolbar-group">
          <button type="button" onClick={() => save("draft")} disabled={!request || busy !== null || !name.trim()}>
            Save draft
          </button>
          <button
            type="button"
            onClick={() => save("published")}
            disabled={!request || busy !== null || !name.trim() || errors > 0}
            title={errors > 0 ? "Fix the broken rules before publishing" : "Publish so staff can see it"}
          >
            Publish
          </button>
          {saved && (
            <button type="button" className="danger-text" onClick={removeSaved} disabled={busy !== null}>
              Delete
            </button>
          )}
          <label className="inline">
            <span className="sr-only">Open a saved schedule</span>
            <select
              value=""
              onChange={(e) => e.target.value && openSaved(Number(e.target.value))}
              disabled={!schedules.length || busy !== null}
            >
              <option value="">{schedules.length ? `Open saved (${schedules.length})…` : "No saved schedules"}</option>
              {schedules.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.status} · ${Math.round(s.labor_cost).toLocaleString()}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="status-row" aria-live="polite">
        {busy && <span className="pill busy">{busy}</span>}
        {error && <span className="pill error">{error}</span>}
        {notice && <span className="pill ok">{notice}</span>}
        {!busy && !error && !notice && request && (
          <span className="hint">
            {weekLabel(weekStart)} · drag or resize a shift to edit it, click one for more options
          </span>
        )}
      </div>

      <main className="layout">
        <section className="main-col">
          {request && weekStart && (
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
            <CoverageGrid key={weekStart} request={request} coverage={evaluation.coverage} actual={actual} />
          )}
        </section>
        <aside className="side-col">
          <SwapInbox
            store={store}
            onApproved={(id) => {
              refreshList();
              if (saved?.id === id) openSaved(id).then(() => setNotice("Swap approved. The published schedule was updated."));
              else setNotice("Swap approved. The published schedule was updated.");
            }}
          />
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
    </>
  );
}
