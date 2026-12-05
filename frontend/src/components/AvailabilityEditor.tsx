import { useEffect, useRef, useState } from "react";
import type { Window } from "../types";
import { DAYS, fmtHour } from "../time";

/** 0 = not available, 1 = available, 2 = available and preferred */
type Cell = 0 | 1 | 2;
type Grid = Cell[][];

interface Props {
  availability: Window[];
  preferred: Window[];
  openHour: number;
  closeHour: number;
  onChange: (availability: Window[], preferred: Window[]) => void;
  disabled?: boolean;
}

function toGrid(av: Window[], pref: Window[], open: number, close: number): Grid {
  const g: Grid = DAYS.map(() => Array.from({ length: close - open }, () => 0 as Cell));
  const mark = (ws: Window[], v: Cell) =>
    ws.forEach((w) => {
      for (let h = Math.max(w.start, open); h < Math.min(w.end, close); h++) {
        g[w.day][h - open] = Math.max(g[w.day][h - open], v) as Cell;
      }
    });
  mark(av, 1);
  mark(pref, 2);
  return g;
}

function toWindows(g: Grid, open: number, min: Cell): Window[] {
  const out: Window[] = [];
  g.forEach((row, day) => {
    let start: number | null = null;
    row.forEach((v, i) => {
      if (v >= min && start === null) start = i;
      if (v < min && start !== null) {
        out.push({ day, start: open + start, end: open + i });
        start = null;
      }
    });
    if (start !== null) out.push({ day, start: open + start, end: open + row.length });
  });
  return out;
}

const LABELS = ["Not available", "Available", "Preferred"];

/** Click or drag across hours. Each click cycles: not available → available → preferred. */
export default function AvailabilityEditor({ availability, preferred, openHour, closeHour, onChange, disabled }: Props) {
  const [grid, setGrid] = useState<Grid>(() => toGrid(availability, preferred, openHour, closeHour));
  const paint = useRef<Cell | null>(null);

  // Reset when a different person (or saved data) is loaded.
  const sig = JSON.stringify([availability, preferred, openHour, closeHour]);
  const lastSig = useRef(sig);
  useEffect(() => {
    if (sig !== lastSig.current) {
      lastSig.current = sig;
      setGrid(toGrid(availability, preferred, openHour, closeHour));
    }
  }, [sig, availability, preferred, openHour, closeHour]);

  useEffect(() => {
    const stop = () => (paint.current = null);
    window.addEventListener("pointerup", stop);
    return () => window.removeEventListener("pointerup", stop);
  }, []);

  const commit = (g: Grid) => {
    setGrid(g);
    const av = toWindows(g, openHour, 1);
    const pref = toWindows(g, openHour, 2);
    lastSig.current = JSON.stringify([av, pref, openHour, closeHour]);
    onChange(av, pref);
  };

  const set = (day: number, i: number, v: Cell) => {
    if (grid[day][i] === v) return;
    commit(grid.map((row, d) => (d === day ? row.map((c, j) => (j === i ? v : c)) : row)));
  };

  const setDay = (day: number, v: Cell) =>
    commit(grid.map((row, d) => (d === day ? row.map(() => v) : row)));

  const hours = Array.from({ length: closeHour - openHour }, (_, i) => openHour + i);

  return (
    <div className="avail">
      <div className="avail-legend">
        <span><i className="sw a0" /> not available</span>
        <span><i className="sw a1" /> available</span>
        <span><i className="sw a2" /> preferred</span>
        <span className="muted">Click or drag to change</span>
      </div>
      <div className="avail-scroll">
        <table className="avail-grid" onPointerLeave={() => (paint.current = null)}>
          <thead>
            <tr>
              <th />
              {hours.map((h) => (
                <th key={h} scope="col">{fmtHour(h)}</th>
              ))}
              <th />
            </tr>
          </thead>
          <tbody>
            {DAYS.map((day, d) => (
              <tr key={day}>
                <th scope="row">{day}</th>
                {hours.map((h, i) => {
                  const v = grid[d][i];
                  return (
                    <td key={h}>
                      <button
                        type="button"
                        className={`cell a${v}`}
                        disabled={disabled}
                        aria-label={`${day} ${fmtHour(h)}: ${LABELS[v]}`}
                        onPointerDown={(e) => {
                          e.preventDefault();
                          const next = ((v + 1) % 3) as Cell;
                          paint.current = next;
                          set(d, i, next);
                        }}
                        onPointerEnter={() => paint.current !== null && set(d, i, paint.current)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            set(d, i, ((v + 1) % 3) as Cell);
                          }
                        }}
                      />
                    </td>
                  );
                })}
                <td className="day-actions">
                  <button type="button" className="link" disabled={disabled} onClick={() => setDay(d, 1)}>all</button>
                  <button type="button" className="link" disabled={disabled} onClick={() => setDay(d, 0)}>none</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
