import type { Forecast, ScheduleRequest, ScheduleResult, Shift, Store } from "./types";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  stores: () => call<Store[]>("/stores"),
  forecast: (store: string) => call<Forecast>(`/forecast/${encodeURIComponent(store)}`),
  demoRequest: (store: string, nStaff: number) =>
    call<ScheduleRequest>(
      `/demo/request?store=${encodeURIComponent(store)}&n_staff=${nStaff}`,
    ),
  schedule: (req: ScheduleRequest) =>
    call<ScheduleResult>("/schedule", { method: "POST", body: JSON.stringify(req) }),
  evaluate: (request: ScheduleRequest, shifts: Shift[]) =>
    call<ScheduleResult>("/evaluate", {
      method: "POST",
      body: JSON.stringify({ request, shifts }),
    }),
};
