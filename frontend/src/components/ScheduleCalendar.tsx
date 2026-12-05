import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import type { EventChangeArg, EventClickArg, EventInput } from "@fullcalendar/core";
import { useMemo } from "react";
import type { ScheduleRequest, Shift, Violation } from "../types";
import { dayIndex, endHour, toIso } from "../time";
import type { Selected } from "../pages/SchedulePage";

interface Props {
  request: ScheduleRequest;
  shifts: Shift[];
  weekStart: string;
  colors: Record<string, string>;
  violations: Violation[];
  onChange: (shifts: Shift[]) => void;
  onSelect: (sel: Selected) => void;
}

// Rules that point at a specific person's shift on a specific day.
const PERSONAL_RULES = new Set(["availability", "shift_length", "opening_hours", "one_shift_per_day", "min_rest"]);

const pad = (n: number) => `${String(n).padStart(2, "0")}:00:00`;

export default function ScheduleCalendar({
  request, shifts, weekStart, colors, violations, onChange, onSelect,
}: Props) {
  const names = useMemo(
    () => Object.fromEntries(request.staff.map((s) => [s.id, s])),
    [request.staff],
  );

  const flagged = useMemo(() => {
    const set = new Set<string>();
    for (const v of violations) {
      if (v.severity !== "error") continue;
      if (v.staff_id && v.day !== null && PERSONAL_RULES.has(v.rule)) set.add(`${v.staff_id}:${v.day}`);
      if (v.staff_id && v.rule === "max_hours") set.add(`${v.staff_id}:*`);
    }
    return set;
  }, [violations]);

  const events: EventInput[] = shifts.map((s, i) => {
    const staff = names[s.staff_id];
    const bad = flagged.has(`${s.staff_id}:${s.day}`) || flagged.has(`${s.staff_id}:*`);
    const barista = staff?.skills.includes("barista");
    return {
      id: String(i),
      title: `${staff?.name ?? s.staff_id}${barista ? " ★" : ""}`,
      start: toIso(weekStart, s.day, s.start),
      end: toIso(weekStart, s.day, s.end),
      backgroundColor: colors[s.staff_id],
      borderColor: bad ? "var(--danger)" : colors[s.staff_id],
      classNames: bad ? ["shift", "shift-bad"] : ["shift"],
    };
  });

  const handleChange = (arg: EventChangeArg) => {
    const i = Number(arg.event.id);
    const { start, end } = arg.event;
    if (!start || !end) return arg.revert();
    const next = shifts.slice();
    next[i] = { ...next[i], day: dayIndex(start), start: start.getHours(), end: endHour(start, end) };
    onChange(next);
  };

  const handleClick = (arg: EventClickArg) => {
    const i = Number(arg.event.id);
    onSelect({ index: i, shift: shifts[i] });
  };

  const { open_hour, close_hour } = request.rules;

  return (
    <div className="card calendar-card">
      <FullCalendar
        plugins={[timeGridPlugin, interactionPlugin]}
        initialView="timeGridWeek"
        initialDate={weekStart}
        key={weekStart}
        firstDay={1}
        headerToolbar={false}
        dayHeaderFormat={{ weekday: "short", month: "numeric", day: "numeric", omitCommas: true }}
        allDaySlot={false}
        slotMinTime={pad(Math.max(open_hour - 1, 0))}
        slotMaxTime={pad(Math.min(close_hour + 1, 24))}
        slotDuration="01:00:00"
        snapDuration="01:00:00"
        businessHours={{ daysOfWeek: [0, 1, 2, 3, 4, 5, 6], startTime: pad(open_hour), endTime: pad(close_hour) }}
        height="auto"
        expandRows
        editable
        eventDurationEditable
        eventOverlap
        slotEventOverlap={false}
        eventMinHeight={18}
        events={events}
        eventChange={handleChange}
        eventClick={handleClick}
        eventTimeFormat={{ hour: "numeric", meridiem: "short" }}
      />
    </div>
  );
}
