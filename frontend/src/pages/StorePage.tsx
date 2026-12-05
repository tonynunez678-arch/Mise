import { useEffect, useState } from "react";
import { api } from "../api";
import { DAYS, fmtHour } from "../time";
import type { Store } from "../types";

interface Props {
  store: Store;
  onCreated: (store: Store) => void;
  onChanged: () => void;
  onDeleted: () => void;
}

const HOUR_OPTIONS = Array.from({ length: 25 }, (_, h) => h);
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Store settings: hand-entered staffing for new stores, and adding stores. */
export default function StorePage({ store, onCreated, onChanged, onDeleted }: Props) {
  return (
    <main className="store-page">
      {store.demand_mode === "manual" ? (
        <ManualStore key={`${store.id}-${store.open_hour}-${store.close_hour}`} store={store}
                     onChanged={onChanged} onDeleted={onDeleted} />
      ) : (
        <section className="card">
          <h2>{store.name}</h2>
          <p>
            Staffing for this store comes from its <strong>sales forecast</strong>: Mise predicts orders for every
            hour from past sales and converts them to staff needed (1 person per 20 orders/hour).
          </p>
          <p className="muted small">
            Open {fmtHour(store.open_hour)}–{fmtHour(store.close_hour)} · {store.staff_count} people on the team.
            Stores in the sales dataset can't be edited or deleted here.
          </p>
        </section>
      )}
      <AddStore onCreated={onCreated} />
    </main>
  );
}

function ManualStore({ store, onChanged, onDeleted }: Omit<Props, "onCreated">) {
  const [name, setName] = useState(store.name);
  const [openHour, setOpenHour] = useState(store.open_hour);
  const [closeHour, setCloseHour] = useState(store.close_hour);
  const [demand, setDemand] = useState<number[][]>(store.manual_demand ?? []);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [fillValue, setFillValue] = useState(2);

  useEffect(() => setDemand(store.manual_demand ?? []), [store.manual_demand]);

  const hours = Array.from({ length: store.close_hour - store.open_hour }, (_, i) => store.open_hour + i);
  const hoursChanged = openHour !== store.open_hour || closeHour !== store.close_hour;

  const edit = (next: number[][]) => {
    setDemand(next);
    setDirty(true);
    setNotice(null);
  };
  const setCell = (d: number, i: number, v: number) =>
    edit(demand.map((row, dd) => (dd === d ? row.map((x, ii) => (ii === i ? v : x)) : row)));
  const copyDay = (from: number, to: number[]) =>
    edit(demand.map((row, d) => (to.includes(d) ? [...demand[from]] : row)));

  const save = async (body: Parameters<typeof api.updateStore>[1], done: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.updateStore(store.id, body);
      setDirty(false);
      setNotice(done);
      onChanged();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Delete ${store.name}? Its team, schedules and swap requests are deleted too.`)) return;
    setBusy(true);
    try {
      await api.deleteStore(store.id);
      onDeleted();
    } catch (e) {
      setError(errText(e));
      setBusy(false);
    }
  };

  const totalStaffHours = demand.reduce((t, row) => t + row.reduce((a, b) => a + b, 0), 0);

  return (
    <>
      <section className="card">
        <div className="card-head">
          <h2>Store details</h2>
          <button type="button" className="danger-text" onClick={remove} disabled={busy}>Delete store</button>
        </div>
        <div className="form-grid">
          <label>
            Name
            <input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
          </label>
          <label>
            Opens
            <select value={openHour} onChange={(e) => setOpenHour(Number(e.target.value))}>
              {HOUR_OPTIONS.slice(0, 24).map((h) => <option key={h} value={h}>{fmtHour(h)}</option>)}
            </select>
          </label>
          <label>
            Closes
            <select value={closeHour} onChange={(e) => setCloseHour(Number(e.target.value))}>
              {HOUR_OPTIONS.slice(1).map((h) => <option key={h} value={h}>{h === 24 ? "midnight" : fmtHour(h)}</option>)}
            </select>
          </label>
        </div>
        <div className="row">
          <button type="button" disabled={busy || (name.trim() === store.name && !hoursChanged)}
            onClick={() => save({ name: name.trim(), open_hour: openHour, close_hour: closeHour },
              hoursChanged ? "Saved. New hours start with 1 person needed; adjust them below." : "Saved.")}>
            Save details
          </button>
          {hoursChanged && <span className="muted small">Hours you keep keep their staffing.</span>}
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Staff needed per hour</h2>
          <span className="muted small">{totalStaffHours} staff-hours a week</span>
        </div>
        <p className="muted small">
          This store has no sales history, so tell Mise how many people you need each hour in a typical week.
          It schedules against these numbers, with all the same rules (availability, hours, breaks, a barista every hour).
        </p>
        <div className="row tools">
          <button type="button" onClick={() => copyDay(0, [1, 2, 3, 4])}>Copy Mon → Tue–Fri</button>
          <button type="button" onClick={() => copyDay(5, [6])}>Copy Sat → Sun</button>
          <span className="fill-all">
            <label className="inline">
              <span className="sr-only">Value</span>
              <input type="number" min={0} max={20} value={fillValue}
                     onChange={(e) => setFillValue(Math.max(0, Math.min(20, Number(e.target.value))))} />
            </label>
            <button type="button" onClick={() => edit(demand.map((row) => row.map(() => fillValue)))}>Set all</button>
          </span>
        </div>
        <div className="coverage-scroll">
          <table className="staffing-grid">
            <thead>
              <tr>
                <th />
                {hours.map((h) => <th key={h} scope="col">{fmtHour(h)}</th>)}
              </tr>
            </thead>
            <tbody>
              {DAYS.map((day, d) => (
                <tr key={day}>
                  <th scope="row">{day}</th>
                  {hours.map((h, i) => (
                    <td key={h}>
                      <input
                        type="number" min={0} max={20} inputMode="numeric"
                        aria-label={`${day} ${fmtHour(h)} staff needed`}
                        className={`need n${Math.min(demand[d]?.[i] ?? 0, 5)}`}
                        value={demand[d]?.[i] ?? 0}
                        onChange={(e) => setCell(d, i, Math.max(0, Math.min(20, Number(e.target.value) || 0)))}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {error && <p className="pill error">{error}</p>}
        {notice && <p className="pill ok">{notice}</p>}
        <div className="row">
          <button type="button" className="primary" disabled={busy || !dirty}
                  onClick={() => save({ demand }, "Staffing saved. Build a new schedule to use it.")}>
            Save staffing
          </button>
          {dirty && (
            <button type="button" onClick={() => { setDemand(store.manual_demand ?? []); setDirty(false); }}>
              Discard changes
            </button>
          )}
        </div>
      </section>
    </>
  );
}

function AddStore({ onCreated }: { onCreated: (store: Store) => void }) {
  const [name, setName] = useState("");
  const [openHour, setOpenHour] = useState(7);
  const [closeHour, setCloseHour] = useState(18);
  const [sampleTeam, setSampleTeam] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const store = await api.createStore({ name: name.trim(), open_hour: openHour, close_hour: closeHour, sample_team: sampleTeam });
      setName("");
      onCreated(store);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <h2>Add a store</h2>
      <p className="muted small">
        For a cafe without sales history in Mise. You'll set how many staff it needs per hour, then schedule as usual.
      </p>
      <form onSubmit={submit} className="form-grid add-store">
        <label>
          Name
          <input required value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder="e.g. Brooklyn" />
        </label>
        <label>
          Opens
          <select value={openHour} onChange={(e) => setOpenHour(Number(e.target.value))}>
            {HOUR_OPTIONS.slice(0, 24).map((h) => <option key={h} value={h}>{fmtHour(h)}</option>)}
          </select>
        </label>
        <label>
          Closes
          <select value={closeHour} onChange={(e) => setCloseHour(Number(e.target.value))}>
            {HOUR_OPTIONS.slice(1).map((h) => <option key={h} value={h}>{h === 24 ? "midnight" : fmtHour(h)}</option>)}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={sampleTeam} onChange={(e) => setSampleTeam(e.target.checked)} />
          Start with a sample team of 12
        </label>
        <div>
          <button type="submit" className="primary" disabled={busy || !name.trim()}>Add store</button>
        </div>
      </form>
      {error && <p className="pill error">{error}</p>}
    </section>
  );
}
