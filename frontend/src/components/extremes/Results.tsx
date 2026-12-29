import { Download, MapPin } from "lucide-react";
import { useState } from "react";

import type { ArchiveSite } from "../../api/extremesContext";
import { downloadExtremes, type ExtremePeriod, type ExtremesResponse } from "../../api/extremes";
import { formatTimestamp } from "../../lib/format";
import { flyTo } from "../../lib/mapBus";
import { useAppStore } from "../../store/appStore";
import DailyChart from "./DailyChart";
import DayCalendar from "./DayCalendar";
import { dayMs, format, metrics, plDay, quality, spanLabel, windowFor } from "./model";

type PeriodKey = "target" | "comparison";
const periodName = { target: "A", comparison: "B" };

interface Props {
  data: ExtremesResponse;
  sites: ArchiveSite[];
  period: PeriodKey;
  setPeriod: (period: PeriodKey) => void;
  index: number;
  setIndex: (i: number) => void;
  moveWindow: (range: { start: string; end: string }, day: string) => void;
}

export default function Results({ data, sites, period, setPeriod, index, setIndex, moveWindow }: Props) {
  const { query, stations, unit } = data;
  const [selected, setSelected] = useState(0);
  const expert = useAppStore((s) => s.mode === "expert");
  const station = stations[selected];
  const series = station[period]!;
  const day = series.days[index];
  const source = day.source_index === null ? null : station.sources[day.source_index];
  const rain = query.metric === "precipitation_sum";
  const threshold = (query.direction === "gte" ? "≥ " : "≤ ") + format(query.threshold) + " " + unit;
  const periods: PeriodKey[] = station.comparison ? ["target", "comparison"] : ["target"];
  function pick(date: string) {
    setIndex((Date.parse(date) - Date.parse(series.start)) / dayMs);
    document.getElementById("extremes-chart")?.focus();
  }

  return (
    <div className="space-y-3">
      {data.synthetic && (
        <p role="status" className="rounded-md bg-amber-100 px-3 py-2 font-semibold text-amber-950">
          Dane syntetyczne · wymyślone wartości do testów
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{metrics[query.metric].label} · {threshold}</h3>
        <div className="flex gap-1">
          {(["csv", "json"] as const).map((format) => (
            <button type="button" className="ex-button" key={format} onClick={() => downloadExtremes(data, format)}
              aria-label={"Pobierz " + format.toUpperCase()}><Download size={15} aria-hidden />{format.toUpperCase()}</button>
          ))}
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        {data.archive_kind === "hydro_daily" ? "CODZ" : "SYNOP"} · {data.source_field} · {data.temporal_resolution} ·
        baza {query.reference_start}–{query.reference_end} · tylko importy archiwalne
      </p>
      {data.empty_state && (
        <p role="status" className="rounded-md bg-muted p-2">
          {data.empty_state.message} Sprawdź stację i zakres lokalnego importu.
          Bieżące pomiary nie uzupełniają archiwum.
        </p>
      )}
      <div className="flex flex-wrap gap-1">
        {periods.map((key) => (
          <button type="button" className="ex-button" key={key} aria-pressed={period === key} onClick={() => setPeriod(key)}>
            {periodName[key]} · {spanLabel(station[key]!)}
          </button>
        ))}
      </div>
      <div className="space-y-2 border-y border-border py-3">
        <h3 id="extremes-chart" tabIndex={-1} className="font-semibold" aria-live="polite">
          {station.station_name || station.station_id} · {plDay(day.day)}
          <span className="ml-2 text-xl font-bold text-primary">
            {day.value === null ? "brak danych" : format(day.value) + " " + unit}
          </span>
        </h3>
        <DailyChart series={series} query={query} unit={unit} index={index} setIndex={setIndex} />
        <DayCalendar days={series.days} query={query} unit={unit} index={index} setIndex={setIndex} />
        <p className="text-xs text-muted-foreground">
          {quality(day)} · {day.raw_field || data.source_field}
          {source && <> · kod {source.source_station_id} · import {formatTimestamp(source.retrieved_at)}</>}
        </p>
        <div className="flex flex-wrap items-center gap-x-3">
          <span className="text-xs">{station.comparison ? "Nowy zakres bez porównania" : "Pokaż wybrany"}</span>
          {(["day", "month", "year"] as const).map((kind, i) => (
            <button key={kind} type="button" className="ex-link"
              onClick={() => moveWindow(windowFor(day.day, kind), day.day)}>
              {["Dzień", "Miesiąc", "Rok"][i]}
            </button>
          ))}
        </div>
      </div>
      <section>
        <h3 className="font-semibold">Stacje i okresy · {unit}</h3>
        <p className="my-1 text-xs text-muted-foreground">
          Wybierz wiersz, aby zmienić wykres i ranking. Dni zestawiono według kolejności od początku okresu.
        </p>
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr><th className="text-left">Stacja</th><th>Dzień</th><th>Dane</th><th>Próg</th>
                {rain && <th>Suma</th>}<th>Śr.</th><th>Anom.</th></tr>
            </thead>
            <tbody>
              {stations.map((item, i) => periods.map((key) => {
                const row = item[key]!;
                const site = sites.find((s) => s.properties.id === item.station_id);
                const active = selected === i && period === key;
                return (
                  <tr key={item.station_id + key} className={active ? "bg-primary/10" : ""}>
                    <th scope="row" className="text-left">
                      <button type="button" className="text-left font-semibold text-primary underline-offset-2 hover:underline"
                        aria-pressed={active} onClick={() => {
                          setSelected(i);
                          setPeriod(key);
                          if (site) {
                            const [lng, lat] = site.geometry.coordinates;
                            flyTo({ lng, lat, zoom: 8 });
                          }
                        }}>
                        {site && <MapPin className="inline" size={12} aria-hidden />}
                        {periodName[key]} · {item.station_name || site?.properties.name || "Stacja"}
                        <span className="block text-[11px] text-muted-foreground">{item.station_id}{!site && " · poza mapą"}</span>
                      </button>
                    </th>
                    <td>{format(row.days[index].value)}<span className="block text-[11px]">{plDay(row.days[index].day)}</span></td>
                    <td>{row.observed_days}/{row.expected_days}
                      {!row.observed_days && <span className="block text-[11px]">brak danych</span>}
                    </td>
                    <td>{row.observed_days ? row.exceedance_days : "—"}</td>
                    {rain && <td>{format(row.total)}</td>}
                    <td>{format(row.mean)}</td><td>{format(row.reference.anomaly)}</td>
                  </tr>
                );
              }))}
            </tbody>
          </table>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          Dane = dni z pomiarem / oczekiwane. Próg = liczba dni {threshold}. Kreska oznacza brak wyniku.
          {rain && " Suma tylko z dostępnych dni stacji. Nie opisuje natężenia opadu ani rekordu miasta."}
          {query.metric === "water_level" && " Zera wodowskazów są lokalne. Stanów nie porównuj jako wysokości bezwzględnych."}
        </p>
      </section>
      <section className="space-y-2">
        <h3 className="font-semibold">{periodName[period]} · {station.station_name || station.station_id} · {spanLabel(series)}</h3>
        <p className="text-sm">
          Pomiarów {series.observed_days}/{series.expected_days} · braki {series.missing_days} ·
          dni {threshold} — {series.observed_days ? series.exceedance_days : "brak danych"}
          {series.observed_days > 0 && " (" + format(series.exceedance_days * 100 / series.observed_days) + "%)"}
        </p>
        {rain && series.observed_days > 0 && <p className="text-xs">Dni suche (0 mm) · {series.dry_days} · dni z opadem (&gt;0 mm) · {series.wet_days}</p>}
        {series.missing_days > 0 && (
          <p className="rounded bg-amber-100 p-2 text-xs text-amber-950">Niepełny okres. Brakujące dni przerywają epizody. Wyniki dotyczą tylko obserwowanych dni.</p>
        )}
        <Climatology series={series} data={data} />
      </section>
      {series.observed_days > 0 && (
        <section className="grid gap-3 sm:grid-cols-2 md:grid-cols-1 xl:grid-cols-2">
          <div>
            <h3 className="font-semibold">Ranking dni · {query.direction === "gte" ? "najwyższe" : "najniższe"}</h3>
            <table>
              <thead><tr><th>#</th><th>Doba IMGW</th><th>{unit}</th></tr></thead>
              <tbody>
                {series.ranking.map((d) => (
                  <tr key={d.day} className={d.day === day.day ? "bg-primary/10" : ""}>
                    <td>{d.rank}</td>
                    <td><button type="button" className="ex-link" onClick={() => pick(d.day)}>{plDay(d.day)}</button></td>
                    <td>{format(d.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-muted-foreground">Pokazano {series.ranking.length} z {series.observed_days} dni. Remisy od najwcześniejszej daty.</p>
          </div>
          <div>
            <h3 className="font-semibold">Epizody · {threshold}</h3>
            <p className="text-xs text-muted-foreground">
              {series.spell_count ? "Pokazano " + series.spells.length + " z " + series.spell_count + ", od najdłuższego." : "Brak epizodów."}
              {" "}Próg użytkownika, bez oficjalnej klasyfikacji.
            </p>
            <ol>
              {series.spells.map((s) => (
                <li key={s.start} className="border-b border-border py-1">
                  <button type="button" className="ex-link text-left" onClick={() => pick(s.start)}>{spanLabel(s)}</button>
                  <span className="block text-xs">{s.days} {s.days === 1 ? "dzień" : "dni"} · {query.direction === "gte" ? "maks." : "min."} {format(s.peak)} {unit}</span>
                </li>
              ))}
            </ol>
          </div>
        </section>
      )}
      <details>
        <summary>Metoda i źródła</summary>
        <div className="space-y-1 text-xs">
          <p>{data.algorithm}</p>
          <p>Dzień według archiwum. Północ UTC jest znacznikiem dnia, nie godziną pomiaru. Współrzędne pochodzą z aktualnej mapy stacji.</p>
          {rain && <p>Tylko puste pole SMDB ze statusem 9 bez flagi braku pomiaru zaliczamy do suchych dni jako 0 mm. Oryginał zachowujemy w eksporcie.</p>}
          <p>Wygenerowano {formatTimestamp(data.generated_at)} · {data.origin} · {data.archive_kind}</p>
          {source && <p>Wybrana doba · {source.station_name} · {source.import_run_id} · {source.import_source_url}</p>}
          {Object.entries(station.excluded).map(([reason, count]) => (
            <p key={reason}>Pominięte w okresach i bazie · {reason} × {count}</p>
          ))}
          <p>{data.attribution} {data.processed_notice} {data.disclaimer}</p>
        </div>
      </details>
      {expert && (
        <details>
          <summary>JSON · wybrana doba i źródło</summary>
          <pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify({ day, source, excluded: station.excluded }, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}

function Climatology({ series, data }: { series: ExtremePeriod; data: ExtremesResponse }) {
  const { reference } = series;
  const { query, unit } = data;
  const change = reference.anomaly;
  const label = "P" + format(query.percentile);
  return (
    <div className="space-y-2">
      <dl className="grid grid-cols-3 gap-1 rounded bg-muted p-2 text-xs">
        {[
          ["Średnia", series.mean], ["Baza", reference.mean], ["Anomalia", change],
          [label, series.percentile_value], [label + " bazy", reference.percentile_value],
          ["Sezony", reference.valid_years + "/" + reference.seasons.length],
        ].map(([name, value]) => (
          <div key={name}>
            <dt className="text-muted-foreground">{name}</dt>
            <dd className="font-semibold">{typeof value === "number" ? format(value) + " " + unit : value ?? "—"}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs">
        Anomalia to różnica średnich dobowych względem tych samych dat w latach {query.reference_start}–{query.reference_end}.
        To porównanie opisowe, bez oceny trendu ani oficjalnej normy.
      </p>
      {reference.reason && <p className="rounded bg-amber-100 p-2 text-xs text-amber-950">Brak anomalii. {reference.reason}</p>}
      {series.overlaps_reference && <p className="text-xs">Badany okres pokrywa się z częścią bazy.</p>}
      <details>
        <summary>Pokrycie sezonów · {query.reference_start}–{query.reference_end}</summary>
        <p className="text-xs">Baza uśrednia średnie z sezonów o pokryciu ≥90%. Percentyl bazy obejmuje wszystkie ich obserwowane dni.</p>
        <table>
          <thead><tr><th>Rok początku</th><th>Dni</th><th>Pokrycie</th><th>Średnia ({unit})</th><th>≥90%</th></tr></thead>
          <tbody>
            {reference.seasons.map((s) => (
              <tr key={s.year}><td>{s.year}</td><td>{s.observed_days}/{s.expected_days}</td>
                <td>{s.expected_days > 0 ? <progress aria-label={"Pokrycie " + s.year} className="w-16 accent-primary" max={s.expected_days} value={s.observed_days} /> : "—"}</td>
                <td>{format(s.mean)}</td><td>{s.valid ? "tak" : "nie"}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
