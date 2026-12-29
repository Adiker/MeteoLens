import { ChevronLeft, ChevronRight } from "lucide-react";

import type { ExtremePeriod, ExtremesQuery } from "../../api/extremes";
import { dayMs, format, meets, plDay } from "./model";

interface Props {
  series: ExtremePeriod;
  query: ExtremesQuery;
  unit: string;
  index: number;
  setIndex: (index: number) => void;
}

export default function DailyChart({ series, query, unit, index, setIndex }: Props) {
  const { days, start, end } = series;
  const day = days[index].day;
  const values = days.map((d) => d.value ?? 0);
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values) || (low < 0 ? 0 : 1);
  const y = (v: number) => 106 - 100 * (v - low) / (high - low);
  const step = 500 / days.length;
  const width = Math.min(50, step * (days.length > 90 ? 1 : 0.8));

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <label className="ex-label grow">Dzień na mapie
          <input type="date" min={start} max={end} value={day}
            onChange={(e) => {
              const value = e.currentTarget.valueAsNumber;
              if (value >= Date.parse(start) && value <= Date.parse(end)) {
                setIndex((value - Date.parse(start)) / dayMs);
              }
            }} />
        </label>
        <div className="mt-4 flex gap-1">
          <button type="button" className="ex-button" aria-label="Poprzedni dzień"
            disabled={index === 0} onClick={() => setIndex(index - 1)}><ChevronLeft aria-hidden size={18} /></button>
          <button type="button" className="ex-button" aria-label="Następny dzień"
            disabled={index === days.length - 1} onClick={() => setIndex(index + 1)}><ChevronRight aria-hidden size={18} /></button>
        </div>
      </div>
      {series.observed_days > 0 ? (
        <div className="flex gap-2 pt-2">
          <div className="flex shrink-0 flex-col justify-between pb-12 text-right text-xs text-muted-foreground">
            <span>{format(high)}</span>
            <span>{unit}</span>
            <span>{format(low)}</span>
          </div>
          <div className="min-w-0 flex-1">
            <svg role="img" aria-label={"Przebieg dobowy od " + plDay(start) + " do " + plDay(end) + ". Wybierz dzień suwakiem."}
              className="h-28 w-full cursor-crosshair bg-background" viewBox="0 0 500 112" preserveAspectRatio="none"
              onClick={(event) => {
                const rect = event.currentTarget.getBoundingClientRect();
                setIndex(Math.min(days.length - 1, Math.max(0, Math.floor(
                  days.length * (event.clientX - rect.left) / rect.width,
                ))));
              }}>
              <line x2="500" y1={y(0)} y2={y(0)} className="stroke-muted-foreground" />
              {days.map(({ day, value }, i) => {
                const x = step * (i + 0.5);
                return value === null
                  ? <rect key={day} x={x - step / 2} width={step} height="112" className="fill-muted-foreground/30">
                      <title>{plDay(day)} · brak danych</title>
                    </rect>
                  : <rect key={day} x={x - width / 2} width={width}
                      y={Math.min(y(value), y(0)) - (value === 0 ? 1 : 0)}
                      height={Math.max(2, Math.abs(y(value) - y(0)))}
                      className={meets(value, query) ? "fill-violet-700 dark:fill-violet-400" : "fill-teal-700 dark:fill-teal-400"}>
                      <title>{plDay(day)} · {format(value)} {unit}</title>
                    </rect>;
              })}
              {query.threshold >= low && query.threshold <= high && (
                <line x2="500" y1={y(query.threshold)} y2={y(query.threshold)} strokeDasharray="4 4" className="stroke-foreground" />
              )}
              <line x1={(index + 0.5) * step} x2={(index + 0.5) * step}
                y2="112" strokeWidth="2" className="stroke-foreground" />
            </svg>
            <input type="range" min="0" max={days.length - 1} value={index} aria-label="Dzień na wykresie"
              aria-valuetext={plDay(day)} className="block h-6 w-full accent-primary"
              onChange={(e) => setIndex(e.target.valueAsNumber)} />
            <p className="flex justify-between text-xs text-muted-foreground"><span>{plDay(start)}</span><span>{plDay(end)}</span></p>
          </div>
        </div>
      ) : <p role="status">Brak obserwacji w tym okresie.</p>}
      <p className="flex flex-wrap gap-x-3 text-xs">
        <span><span className="mr-1 inline-block size-2 bg-violet-700 dark:bg-violet-400" />spełnia próg</span>
        <span><span className="mr-1 inline-block size-2 bg-teal-700 dark:bg-teal-400" />poza progiem</span>
        <span><span className="mr-1 inline-block size-2 bg-muted-foreground/30" />brak</span>
      </p>
    </div>
  );
}
