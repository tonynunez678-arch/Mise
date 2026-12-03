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
  name: string;
  open_hour: number;
  close_hour: number;
  first_day: string;
  last_day: string;
}

export interface Forecast {
  store: string;
  week_start: string;
  open_hour: number;
  close_hour: number;
  orders: number[][];
  revenue: number[][];
  staff_needed: number[][];
}
