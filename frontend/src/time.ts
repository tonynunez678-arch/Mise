// Map between schedule (day 0-6, whole hours) and real calendar dates.

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const pad = (n: number) => String(n).padStart(2, "0");

/** "2023-06-26" + day 2, hour 9 -> "2023-06-28T09:00:00" (local time). */
export function toIso(weekStart: string, day: number, hour: number): string {
  const [y, m, d] = weekStart.split("-").map(Number);
  const date = new Date(y, m - 1, d + day + Math.floor(hour / 24));
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(hour % 24)}:00:00`;
}

/** Calendar date -> schedule day (0 = Monday). */
export function dayIndex(date: Date): number {
  return (date.getDay() + 6) % 7;
}

/** End date -> hour, treating midnight the next day as 24. */
export function endHour(start: Date, end: Date): number {
  const sameDay = start.toDateString() === end.toDateString();
  return sameDay ? end.getHours() : 24;
}

export function fmtHour(h: number): string {
  const hh = h % 24;
  return `${hh % 12 || 12}${hh < 12 ? "am" : "pm"}`;
}

export const money = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

/** "Mon 6/26" for a day of the week starting at weekStart. */
export function dayLabel(weekStart: string, day: number): string {
  const [y, m, d] = weekStart.split("-").map(Number);
  const date = new Date(y, m - 1, d + day);
  return `${DAYS[day]} ${date.getMonth() + 1}/${date.getDate()}`;
}

export const shiftLabel = (s: { day: number; start: number; end: number }, weekStart?: string) =>
  `${weekStart ? dayLabel(weekStart, s.day) : DAYS[s.day]} ${fmtHour(s.start)}–${fmtHour(s.end)}`;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2023-06-26" -> "Jun 26 – Jul 2, 2023" */
export function weekLabel(weekStart: string): string {
  const [y, m, d] = weekStart.split("-").map(Number);
  const start = new Date(y, m - 1, d);
  const end = new Date(y, m - 1, d + 6);
  const fmt = (x: Date) => `${MONTHS[x.getMonth()]} ${x.getDate()}`;
  return `${fmt(start)} – ${fmt(end)}, ${end.getFullYear()}`;
}
