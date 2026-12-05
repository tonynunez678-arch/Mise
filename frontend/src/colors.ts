import type { Staff } from "./types";

const STAFF_COLORS = [
  "#8a5a3b", "#4f7a65", "#5b6c9c", "#a0563f", "#7a6a2f", "#6b4e7f",
  "#3f7f86", "#9b4f6a", "#55703a", "#80614a", "#4a5d7a", "#8f6b2e",
];

/** A stable color per person, in team order. */
export function staffColors(staff: Pick<Staff, "id">[]): Record<string, string> {
  const map: Record<string, string> = {};
  staff.forEach((s, i) => (map[s.id] = STAFF_COLORS[i % STAFF_COLORS.length]));
  return map;
}
