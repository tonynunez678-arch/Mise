// Mirrors backend/mise/models.py

export type Skill = "barista" | "cashier" | "kitchen";

export interface Window {
  day: number;
  start: number;
  end: number;
}

export interface Staff {
  id: string;
  name: string;
  skills: Skill[];
  hourly_wage: number;
  max_hours_per_week: number;
  availability: Window[];
  preferred: Window[];
}

export interface Rules {
  open_hour: number;
  close_hour: number;
  min_shift_hours: number;
  max_shift_hours: number;
  min_rest_hours: number;
  labor_budget: number | null;
  [key: string]: unknown;
}

export interface Shift {
  staff_id: string;
  day: number;
  start: number;
  end: number;
  paid_hours?: number | null;
}

export interface ScheduleRequest {
  staff: Staff[];
  demand: number[][];
  rules: Rules;
  forecast_orders?: number[][] | null;
  forecast_revenue?: number[][] | null;
  previous?: Shift[] | null;
}

export interface Violation {
  rule: string;
  severity: "error" | "warning";
  message: string;
  staff_id: string | null;
  day: number | null;
}

export interface ScheduleResult {
  status: string;
  shifts: Shift[];
  labor_cost: number;
  hours_by_staff: Record<string, number>;
  understaffed_hours: number;
  overstaffed_hours: number;
  coverage: number[][];
  labor_pct_of_sales: number | null;
  explanations: string[];
  violations: Violation[];
  changed_shifts: number | null;
  solve_time_s: number;
}

export interface Store {
  id: number;
  name: string;
  open_hour: number;
  close_hour: number;
  staff_count: number;
  /** "forecast" = staffing from the sales forecast; "manual" = entered by hand */
  demand_mode: "forecast" | "manual";
  manual_demand: number[][] | null;
}

export interface StoreIn {
  name: string;
  open_hour: number;
  close_hour: number;
  demand?: number[][];
  sample_team: boolean;
}

export interface StaffOut extends Staff {
  store_id: number;
  active: boolean;
}

export type StaffIn = Omit<Staff, "id">;

export type ScheduleStatus = "draft" | "published";

export interface ScheduleSummary {
  id: number;
  store_id: number;
  week_start: string;
  name: string;
  status: ScheduleStatus;
  labor_cost: number;
  shift_count: number;
  updated_at: string;
}

export interface SavedSchedule extends ScheduleSummary {
  shifts: Shift[];
  notes: string | null;
}

export interface Forecast {
  store: string;
  week_start: string;
  open_hour: number;
  close_hour: number;
  orders: number[][] | null;
  revenue: number[][] | null;
  staff_needed: number[][];
  actual_orders: number[][] | null;
  actual_staff_needed: number[][] | null;
}

export interface WeekOption {
  week_start: string;
  has_actuals: boolean;
}

export interface MyShifts {
  schedule: ScheduleSummary | null;
  shifts: Shift[];
  hours: number;
}

export interface SwapCandidate {
  staff_id: string;
  name: string;
  hours_after: number;
  max_hours_per_week: number;
}

export type SwapStatus = "open" | "pending" | "approved" | "declined" | "cancelled";

export interface Swap {
  id: number;
  schedule_id: number;
  week_start: string;
  from_staff_id: string;
  from_name: string;
  to_staff_id: string | null;
  to_name: string | null;
  day: number;
  start: number;
  end: number;
  status: SwapStatus;
  note: string | null;
  decision_note: string | null;
  created_at: string;
  updated_at: string;
}
