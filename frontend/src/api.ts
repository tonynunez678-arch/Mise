import type {
  Forecast, SavedSchedule, ScheduleRequest, ScheduleResult, ScheduleStatus, ScheduleSummary,
  Shift, StaffIn, StaffOut, Store, Violation,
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
const weekQuery = (weekStart?: string) => (weekStart ? `?week_start=${weekStart}` : "");

export const api = {
  stores: () => call<Store[]>("/stores"),
  forecast: (storeId: number, weekStart?: string) =>
    call<Forecast>(`/stores/${storeId}/forecast${weekQuery(weekStart)}`),
  request: (storeId: number, weekStart?: string) =>
    call<ScheduleRequest>(`/stores/${storeId}/request${weekQuery(weekStart)}`),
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
};
