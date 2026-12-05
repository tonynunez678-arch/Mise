import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "../api";
import { shiftLabel } from "../time";
import type { Store, Swap } from "../types";

interface Props {
  store: Store;
  /** Called after an approval changes a published schedule. */
  onApproved: (scheduleId: number) => void;
}

/** Manager's queue of swap requests. */
export default function SwapInbox({ store, onApproved }: Props) {
  const [swaps, setSwaps] = useState<Swap[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () => api.swaps(store.id, { status: "pending,open" }).then(setSwaps).catch(() => {}),
    [store.id],
  );
  useEffect(() => {
    load();
    const t = window.setInterval(load, 15000);
    return () => window.clearInterval(t);
  }, [load]);

  const decide = async (w: Swap, approve: boolean) => {
    setBusy(w.id);
    setError(null);
    try {
      if (approve) {
        await api.approveSwap(w.id);
        onApproved(w.schedule_id);
      } else {
        await api.declineSwap(w.id, window.prompt("Reason for declining (optional)") ?? undefined);
      }
      await load();
    } catch (e) {
      setError(
        e instanceof ApiError && e.violations.length
          ? `${e.message}: ${e.violations.map((v) => v.message).join(" · ")}`
          : e instanceof Error ? e.message : String(e),
      );
    } finally {
      setBusy(null);
    }
  };

  const pending = swaps.filter((w) => w.status === "pending");
  const open = swaps.filter((w) => w.status === "open");
  if (!swaps.length) return null;

  return (
    <div className="card swap-inbox">
      <div className="card-head">
        <h2>Swap requests</h2>
        <span className={`badge ${pending.length ? "warn" : "neutral"}`}>{pending.length} to review</span>
      </div>
      {error && <p className="pill error">{error}</p>}
      <ul className="issues">
        {pending.map((w) => (
          <li key={w.id} className="swap-item">
            <div>
              <strong>{w.from_name} → {w.to_name}</strong>
              <div className="small">{shiftLabel(w, w.week_start)}{w.note ? ` · "${w.note}"` : ""}</div>
            </div>
            <div className="row">
              <button type="button" className="primary" disabled={busy !== null} onClick={() => decide(w, true)}>Approve</button>
              <button type="button" disabled={busy !== null} onClick={() => decide(w, false)}>Decline</button>
            </div>
          </li>
        ))}
        {open.map((w) => (
          <li key={w.id} className="swap-item muted">
            <div className="small">
              {w.from_name} is offering {shiftLabel(w, w.week_start)}. Nobody has taken it yet.
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
