import { ChevronLeft, ChevronRight } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";

import type { ExtremeDay, ExtremesQuery } from "../../api/extremes";
import { cn } from "../../lib/utils";
import { format, meets, plDay } from "./model";

const monthName = new Intl.DateTimeFormat("pl-PL", { month: "long", year: "numeric", timeZone: "UTC" });
const steps: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };

interface Props {
  days: ExtremeDay[];
  query: ExtremesQuery;
  unit: string;
  index: number;
  setIndex: (i: number) => void;
}

export default function DayCalendar({ days, query, unit, index, setIndex }: Props) {
  const [open, setOpen] = useState(false);
  const day = days[index].day;
  const month = day.slice(0, 7);
  const first = days.findIndex((d) => d.day.startsWith(month));
  const next = days.findIndex((d) => d.day.slice(0, 7) > month);
  const end = next < 0 ? days.length : next;
  const offset = (new Date(days[first].day).getUTCDay() + 6) % 7;
  const current = useRef<HTMLButtonElement>(null);
  const focusRequested = useRef(false);

  function jump(i: number) {
    if (i === index || i < 0 || i >= days.length) return;
    focusRequested.current = true;
    setIndex(i);
  }

  // Moving across a month boundary replaces the button that owned focus.
  // Updating the date from the chart or slider must never steal focus.
  useLayoutEffect(() => {
    if (focusRequested.current) current.current?.focus();
    focusRequested.current = false;
  }, [index]);

  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Kalendarz · {monthName.format(new Date(day))}</summary>
      {open && (
        <>
          <div className="mb-1 flex items-center justify-between gap-2">
            <button type="button" className="ex-button" aria-label="Poprzedni miesiąc"
              disabled={first === 0} onClick={() => jump(first - 1)}>
              <ChevronLeft size={16} aria-hidden />
            </button>
            <p className="text-center text-xs text-muted-foreground">
              {unit} · strzałki zmieniają dzień lub tydzień. Kreska oznacza brak pomiaru.
            </p>
            <button type="button" className="ex-button" aria-label="Następny miesiąc"
              disabled={next < 0} onClick={() => jump(next)}>
              <ChevronRight size={16} aria-hidden />
            </button>
          </div>
          <div className="grid grid-cols-7 gap-1 text-center text-xs">
            {["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"].map((name) => <span key={name}>{name}</span>)}
            {days.slice(first, end).map(({ day, value }, i) => {
              const selected = index === first + i;
              const hit = value !== null && meets(value, query);
              const label = value === null ? "brak danych"
                : format(value) + " " + unit + (hit ? ", spełnia próg" : ", poza progiem");
              return (
                <button key={day} type="button" ref={selected ? current : null}
                  tabIndex={selected ? 0 : -1} aria-pressed={selected}
                  aria-label={plDay(day) + " · " + label}
                  className={cn(
                    "min-h-11 rounded py-1",
                    value === null ? "bg-muted text-muted-foreground"
                      : hit ? "bg-violet-700 text-white" : "bg-teal-100 text-teal-950 dark:bg-teal-900 dark:text-teal-50",
                    selected && "ring-2 ring-foreground",
                  )}
                  style={i === 0 ? { gridColumnStart: offset + 1 } : undefined}
                  onClick={() => setIndex(first + i)}
                  onKeyDown={(event) => {
                    const step = steps[event.key];
                    if (step) {
                      event.preventDefault();
                      jump(first + i + step);
                    }
                  }}>
                  <span className="block text-[11px]">{Number(day.slice(-2))}</span>
                  <span className="font-bold">{format(value)}</span>
                </button>
              );
            })}
          </div>
        </>
      )}
    </details>
  );
}
