import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "../api";
import AvailabilityEditor from "../components/AvailabilityEditor";
import { fmtHour, shiftLabel } from "../time";
import type { MyShifts, Shift, StaffOut, Store, Swap, SwapCandidate, Window } from "../types";

const STATUS_TEXT: Record<Swap["status"], string> = {
  open: "Offered to anyone",
  pending: "Waiting for manager",
  approved: "Approved",
  declined: "Declined",
  cancelled: "Cancelled",
};

const remembered = (storeId: number) => {
  try {
    return localStorage.getItem(`mise:me:${storeId}`);
  } catch {
    return null;
  }
};
const remember = (storeId: number, id: string) => {
  try {
    localStorage.setItem(`mise:me:${storeId}`, id);
  } catch {
    /* storage unavailable */
  }
};

const errText = (e: unknown) =>
  e instanceof ApiError && e.violations.length
    ? `${e.message}: ${e.violations.map((v) => v.message).join(" · ")}`
    : e instanceof Error
      ? e.message
      : String(e);

/** What a team member sees on their phone: their shifts, swaps and availability. */
export default function StaffPage({ store }: { store: Store }) {
  const [team, setTeam] = useState<StaffOut[]>([]);
  const [meId, setMeId] = useState<string>("");
  const [mine, setMine] = useState<MyShifts | null>(null);
  const [swaps, setSwaps] = useState<Swap[]>([]);
  const [giving, setGiving] = useState<Shift | null>(null);
  const [candidates, setCandidates] = useState<SwapCandidate[] | null>(null);
  const [target, setTarget] = useState<string>(""); // "" = anyone
  const [note, setNote] = useState("");
  const [avail, setAvail] = useState<{ availability: Window[]; preferred: Window[] } | null>(null);
  const [availDirty, setAvailDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    api.staff(store.id).then((t) => {
      setTeam(t);
      const saved = remembered(store.id);
      setMeId(t.some((p) => p.id === saved) ? saved! : "");
    });
  }, [store.id]);

  const me = team.find((p) => p.id === meId) ?? null;

  const load = useCallback(async () => {
    if (!meId) return;
    const [m, s] = await Promise.all([api.myShifts(meId), api.swaps(store.id, { staffId: meId })]);
    setMine(m);
    setSwaps(s);
  }, [meId, store.id]);

  useEffect(() => {
    setGiving(null);
    setError(null);
    setNotice(null);
    setAvailDirty(false);
    if (me) setAvail({ availability: me.availability, preferred: me.preferred });
    load().catch((e) => setError(errText(e)));
  }, [load, me]);

  const act = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(done);
      await load();
      return true;
    } catch (e) {
      setError(errText(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const startGive = async (s: Shift) => {
    setGiving(s);
    setTarget("");
    setNote("");
    setCandidates(null);
    try {
      setCandidates(await api.swapCandidates(meId, s));
    } catch (e) {
      setError(errText(e));
    }
  };

  const sendSwap = async () => {
    if (!giving) return;
    const who = candidates?.find((c) => c.staff_id === target)?.name;
    const ok = await act(
      () => api.createSwap({ from_staff_id: meId, day: giving.day, start: giving.start, end: giving.end,
                             to_staff_id: target || null, note: note || undefined }),
      who ? `Asked ${who}. Your manager will approve it.` : "Offered to the team. Anyone who can take it will see it.",
    );
    if (ok) setGiving(null);
  };

  const saveAvailability = async () => {
    if (!avail) return;
    const ok = await act(
      () => api.setAvailability(meId, avail.availability, avail.preferred).then((updated) =>
        setTeam((t) => t.map((p) => (p.id === updated.id ? updated : p)))),
      "Availability saved. Your manager's next schedule will use it.",
    );
    if (ok) setAvailDirty(false);
  };

  const weekStart = mine?.schedule?.week_start;
  const activeFor = (s: Shift) =>
    swaps.find((w) => w.from_staff_id === meId && w.day === s.day && w.start === s.start && w.end === s.end
      && (w.status === "open" || w.status === "pending"));
  const openOffers = swaps.filter((w) => w.status === "open" && w.from_staff_id !== meId);
  const myRequests = swaps.filter((w) => w.from_staff_id === meId || w.to_staff_id === meId);

  return (
    <main className="staff-page">
      <section className="card">
        <label className="who">
          I am
          <select value={meId} onChange={(e) => { setMeId(e.target.value); remember(store.id, e.target.value); }}>
            <option value="">Choose your name…</option>
            {team.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </label>
        <p className="muted small">Demo mode: pick any team member. A real deployment would use logins.</p>
      </section>

      {error && <p className="pill error">{error}</p>}
      {notice && <p className="pill ok">{notice}</p>}

      {me && (
        <>
          <section className="card">
            <div className="card-head">
              <h2>My shifts</h2>
              {mine?.schedule && (
                <span className="muted small">
                  {mine.schedule.name} · {mine.hours}h of {me.max_hours_per_week}h
                </span>
              )}
            </div>
            {!mine?.schedule ? (
              <p className="muted">No published schedule yet. Check back once your manager publishes one.</p>
            ) : mine.shifts.length === 0 ? (
              <p className="muted">You're not scheduled this week.</p>
            ) : (
              <ul className="my-shifts">
                {mine.shifts.map((s) => {
                  const active = activeFor(s);
                  return (
                    <li key={`${s.day}-${s.start}`}>
                      <div>
                        <strong>{shiftLabel(s, weekStart)}</strong>
                        <span className="muted small"> · {s.paid_hours}h</span>
                        {active && <span className="badge neutral">{STATUS_TEXT[active.status]}{active.to_name ? `: ${active.to_name}` : ""}</span>}
                      </div>
                      {!active && (
                        <button type="button" onClick={() => startGive(s)} disabled={busy}>Give away</button>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}

            {giving && (
              <div className="give-panel">
                <h3>Give away {shiftLabel(giving, weekStart)}</h3>
                {candidates === null ? (
                  <p className="muted small">Checking who can take it…</p>
                ) : (
                  <>
                    <label>
                      Ask
                      <select value={target} onChange={(e) => setTarget(e.target.value)}>
                        <option value="">Anyone who can take it</option>
                        {candidates.map((c) => (
                          <option key={c.staff_id} value={c.staff_id}>
                            {c.name} ({c.hours_after}h of {c.max_hours_per_week}h after)
                          </option>
                        ))}
                      </select>
                    </label>
                    <p className="muted small">
                      {candidates.length
                        ? `${candidates.length} coworker${candidates.length === 1 ? "" : "s"} can take it without breaking a rule (availability, hours, rest, barista coverage).`
                        : "Nobody can take this shift without breaking a rule. You can still offer it, and your manager can adjust the schedule."}
                    </p>
                    <label>
                      Note (optional)
                      <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="e.g. dentist appointment" />
                    </label>
                    <div className="row">
                      <button type="button" className="primary" onClick={sendSwap} disabled={busy}>Send request</button>
                      <button type="button" onClick={() => setGiving(null)}>Cancel</button>
                    </div>
                  </>
                )}
              </div>
            )}
          </section>

          <section className="card">
            <h2>Shifts up for grabs</h2>
            {openOffers.length === 0 ? (
              <p className="muted small">No open shifts right now.</p>
            ) : (
              <ul className="my-shifts">
                {openOffers.map((w) => (
                  <li key={w.id}>
                    <div>
                      <strong>{shiftLabel(w, w.week_start)}</strong>
                      <span className="muted small"> · from {w.from_name}{w.note ? ` · "${w.note}"` : ""}</span>
                    </div>
                    <button type="button" className="primary" disabled={busy}
                      onClick={() => act(() => api.takeSwap(w.id, meId), "You're down for it. Your manager will approve it.")}>
                      Take shift
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card">
            <h2>My requests</h2>
            {myRequests.length === 0 ? (
              <p className="muted small">Nothing yet.</p>
            ) : (
              <ul className="my-shifts">
                {myRequests.map((w) => (
                  <li key={w.id}>
                    <div>
                      <strong>{shiftLabel(w, w.week_start)}</strong>
                      <span className="muted small">
                        {" "}· {w.from_staff_id === meId ? `to ${w.to_name ?? "anyone"}` : `from ${w.from_name}`}
                      </span>
                      <span className={`badge ${w.status === "approved" ? "good" : w.status === "declined" ? "bad" : "neutral"}`}>
                        {STATUS_TEXT[w.status]}
                      </span>
                      {w.decision_note && <div className="muted small">Manager: "{w.decision_note}"</div>}
                    </div>
                    {w.from_staff_id === meId && (w.status === "open" || w.status === "pending") && (
                      <button type="button" disabled={busy}
                        onClick={() => act(() => api.cancelSwap(w.id, meId), "Request cancelled.")}>
                        Cancel
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <h2>My availability</h2>
              <span className="muted small">Open {fmtHour(store.open_hour)}–{fmtHour(store.close_hour)}</span>
            </div>
            {avail && (
              <AvailabilityEditor
                availability={avail.availability}
                preferred={avail.preferred}
                openHour={store.open_hour}
                closeHour={store.close_hour}
                onChange={(availability, preferred) => {
                  setAvail({ availability, preferred });
                  setAvailDirty(true);
                }}
              />
            )}
            <div className="row">
              <button type="button" className="primary" onClick={saveAvailability} disabled={busy || !availDirty}>
                Save availability
              </button>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
