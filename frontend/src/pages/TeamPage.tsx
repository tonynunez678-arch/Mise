import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import AvailabilityEditor from "../components/AvailabilityEditor";
import { staffColors } from "../colors";
import type { Skill, StaffIn, StaffOut, Store } from "../types";

const SKILLS: Skill[] = ["barista", "cashier", "kitchen"];

const blank = (): StaffIn => ({
  name: "",
  skills: ["cashier"],
  hourly_wage: 18,
  max_hours_per_week: 24,
  availability: [],
  preferred: [],
});

const hoursAvailable = (p: StaffIn) => p.availability.reduce((t, w) => t + (w.end - w.start), 0);

export default function TeamPage({ store, onChanged }: { store: Store; onChanged: () => void }) {
  const [staff, setStaff] = useState<StaffOut[]>([]);
  const [editingId, setEditingId] = useState<string | "new" | null>(null);
  const [draft, setDraft] = useState<StaffIn>(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => api.staff(store.id).then(setStaff).catch((e) => setError(String(e))), [store.id]);
  useEffect(() => {
    load();
  }, [load]);

  const colors = useMemo(() => staffColors(staff), [staff]);

  const edit = (p: StaffOut | null) => {
    setError(null);
    setNotice(null);
    if (p === null) {
      setEditingId("new");
      setDraft(blank());
    } else {
      setEditingId(p.id);
      const { id: _id, store_id: _s, active: _a, ...rest } = p;
      setDraft(rest);
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const saved =
        editingId === "new" ? await api.createStaff(store.id, draft) : await api.updateStaff(editingId!, draft);
      setNotice(`Saved ${saved.name}. New schedules will use these details.`);
      setEditingId(saved.id);
      await load();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!editingId || editingId === "new") return;
    if (!window.confirm(`Remove ${draft.name} from the team? Saved schedules keep their shifts.`)) return;
    setBusy(true);
    try {
      await api.deleteStaff(editingId);
      setNotice(`${draft.name} was removed from the team.`);
      setEditingId(null);
      await load();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleSkill = (s: Skill) =>
    setDraft((d) => ({ ...d, skills: d.skills.includes(s) ? d.skills.filter((x) => x !== s) : [...d.skills, s] }));

  const baristas = staff.filter((p) => p.skills.includes("barista")).length;

  return (
    <main className="layout team-layout">
      <section className="card">
        <div className="card-head">
          <h2>
            {store.name} team · {staff.length} people · {baristas} baristas
          </h2>
          <button type="button" className="primary" onClick={() => edit(null)}>
            Add person
          </button>
        </div>
        <ul className="team-list">
          {staff.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                className={`team-row ${editingId === p.id ? "active" : ""}`}
                onClick={() => edit(p)}
              >
                <span className="dot" style={{ background: colors[p.id] }} />
                <span className="pname">
                  {p.name}
                  {p.skills.includes("barista") && <span className="star" title="Trained barista">★</span>}
                </span>
                <span className="muted small">{p.skills.join(", ")}</span>
                <span className="muted small num">${p.hourly_wage.toFixed(2)}/h</span>
                <span className="muted small num">max {p.max_hours_per_week}h</span>
                <span className="muted small num">{hoursAvailable(p)}h available</span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="card">
        {editingId === null ? (
          <p className="muted">Pick someone to edit their details and availability, or add a new person.</p>
        ) : (
          <form onSubmit={submit} className="staff-form">
            <div className="card-head">
              <h2>{editingId === "new" ? "New team member" : `Edit ${draft.name || "person"}`}</h2>
              <button type="button" className="icon" onClick={() => setEditingId(null)} aria-label="Close">×</button>
            </div>
            <div className="form-grid">
              <label>
                Name
                <input required value={draft.name} maxLength={120}
                       onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              </label>
              <label>
                Hourly wage ($)
                <input type="number" min={1} max={500} step={0.25} required value={draft.hourly_wage}
                       onChange={(e) => setDraft({ ...draft, hourly_wage: Number(e.target.value) })} />
              </label>
              <label>
                Max hours / week
                <input type="number" min={0} max={80} required value={draft.max_hours_per_week}
                       onChange={(e) => setDraft({ ...draft, max_hours_per_week: Number(e.target.value) })} />
              </label>
              <fieldset className="skills">
                <legend>Skills</legend>
                {SKILLS.map((s) => (
                  <label key={s} className="check">
                    <input type="checkbox" checked={draft.skills.includes(s)} onChange={() => toggleSkill(s)} />
                    {s}
                  </label>
                ))}
              </fieldset>
            </div>
            <h3>Weekly availability</h3>
            <AvailabilityEditor
              availability={draft.availability}
              preferred={draft.preferred}
              openHour={store.open_hour}
              closeHour={store.close_hour}
              onChange={(availability, preferred) => setDraft((d) => ({ ...d, availability, preferred }))}
            />
            {error && <p className="pill error">{error}</p>}
            {notice && <p className="pill ok">{notice}</p>}
            <div className="row">
              <button type="submit" className="primary" disabled={busy}>
                {editingId === "new" ? "Add to team" : "Save changes"}
              </button>
              {editingId !== "new" && (
                <button type="button" className="danger-text" onClick={remove} disabled={busy}>
                  Remove from team
                </button>
              )}
            </div>
          </form>
        )}
        {editingId === null && notice && <p className="pill ok">{notice}</p>}
      </section>
    </main>
  );
}
