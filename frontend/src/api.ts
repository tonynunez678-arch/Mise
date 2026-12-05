import type {
  Forecast, SavedSchedule, ScheduleRequest, ScheduleResult, ScheduleStatus, ScheduleSummary,
  MyShifts, Shift, StaffIn, StaffOut, Store, StoreIn, Swap, SwapCandidate, Violation, WeekOption, Window,
} from "./types";

/** An API error, with rule violations when the server rejected a schedule. */
export class ApiError extends Error {
  violations: Violation[];
  status: number;
  constructor(status: number, message: string, violations: Violation[] = []) {
    super(message);
    this.status = status;
    this.violations = violations;
  }
}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg}, ...]
    return detail
      .map((d) => {
        const field = (d.loc ?? []).filter((x: unknown) => x !== "body").join(".");
        const msg = String(d.msg ?? "").replace(/^Value error, /, "");
        return field ? `${field}: ${msg}` : msg;
      })
      .join("; ");
  }
  return JSON.stringify(detail);
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let body: { detail?: unknown; violations?: Violation[] } = {};
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, body.detail ? describe(body.detail) : res.statusText, body.violations);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });
const forecastQuery = (weekStart?: string, weather = false) => {
  const q = new URLSearchParams();
  if (weekStart) q.set("week_start", weekStart);
  if (weather) q.set("weather", "true");
  return q.size ? `?${q}` : "";
};

export const api = {
  stores: () => call<Store[]>("/stores"),
  weeks: (storeId: number) => call<WeekOption[]>(`/stores/${storeId}/weeks`),
  createStore: (data: StoreIn) => call<Store>("/stores", json("POST", data)),
  updateStore: (id: number, data: Partial<Omit<StoreIn, "sample_team">>) =>
    call<Store>(`/stores/${id}`, json("PUT", data)),
  deleteStore: (id: number) => call<void>(`/stores/${id}`, { method: "DELETE" }),
  forecast: (storeId: number, weekStart?: string, weather = false) =>
    call<Forecast>(`/stores/${storeId}/forecast${forecastQuery(weekStart, weather)}`),
  request: (storeId: number, weekStart?: string, weather = false) =>
    call<ScheduleRequest>(`/stores/${storeId}/request${forecastQuery(weekStart, weather)}`),
  schedule: (req: ScheduleRequest) => call<ScheduleResult>("/schedule", json("POST", req)),
  evaluate: (request: ScheduleRequest, shifts: Shift[]) =>
    call<ScheduleResult>("/evaluate", json("POST", { request, shifts })),

  staff: (storeId: number, includeInactive = false) =>
    call<StaffOut[]>(`/stores/${storeId}/staff${includeInactive ? "?include_inactive=true" : ""}`),
  createStaff: (storeId: number, data: StaffIn) => call<StaffOut>(`/stores/${storeId}/staff`, json("POST", data)),
  updateStaff: (id: string, data: StaffIn) => call<StaffOut>(`/staff/${id}`, json("PUT", data)),
  deleteStaff: (id: string) => call<void>(`/staff/${id}`, { method: "DELETE" }),

  schedules: (storeId: number) => call<ScheduleSummary[]>(`/stores/${storeId}/schedules`),
  savedSchedule: (id: number) => call<SavedSchedule>(`/schedules/${id}`),
  saveSchedule: (data: {
    store_id: number; week_start: string; name: string; shifts: Shift[]; status: ScheduleStatus;
  }) => call<SavedSchedule>("/schedules", json("POST", data)),
  updateSchedule: (id: number, data: { name?: string; shifts?: Shift[]; status?: ScheduleStatus }) =>
    call<SavedSchedule>(`/schedules/${id}`, json("PUT", data)),
  deleteSchedule: (id: number) => call<void>(`/schedules/${id}`, { method: "DELETE" }),

  // Staff self-service
  myShifts: (staffId: string) => call<MyShifts>(`/staff/${staffId}/shifts`),
  setAvailability: (staffId: string, availability: Window[], preferred: Window[]) =>
    call<StaffOut>(`/staff/${staffId}/availability`, json("PUT", { availability, preferred })),
  swapCandidates: (staffId: string, s: Pick<Shift, "day" | "start" | "end">) =>
    call<SwapCandidate[]>(`/staff/${staffId}/swap-candidates?day=${s.day}&start=${s.start}&end=${s.end}`),

  // Swaps
  swaps: (storeId: number, opts: { status?: string; staffId?: string } = {}) => {
    const q = new URLSearchParams();
    if (opts.status) q.set("status", opts.status);
    if (opts.staffId) q.set("staff_id", opts.staffId);
    return call<Swap[]>(`/stores/${storeId}/swaps${q.size ? `?${q}` : ""}`);
  },
  createSwap: (data: { from_staff_id: string; day: number; start: number; end: number; to_staff_id: string | null; note?: string }) =>
    call<Swap>("/swaps", json("POST", data)),
  takeSwap: (id: number, staffId: string) => call<Swap>(`/swaps/${id}/take`, json("POST", { staff_id: staffId })),
  cancelSwap: (id: number, staffId: string) => call<Swap>(`/swaps/${id}/cancel`, json("POST", { staff_id: staffId })),
  approveSwap: (id: number, note?: string) => call<Swap>(`/swaps/${id}/approve`, json("POST", { note: note ?? null })),
  declineSwap: (id: number, note?: string) => call<Swap>(`/swaps/${id}/decline`, json("POST", { note: note ?? null })),
};
