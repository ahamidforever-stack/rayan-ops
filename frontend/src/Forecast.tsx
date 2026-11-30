import { useEffect, useState } from "react";
import { api } from "./api";
import { AlertList, Bar, money } from "./Dashboard";

type Scenario = { rooms: Record<string, { room: string; children_peak: number; required_peak: number; needed_hours: number }>; needed_hours: number; required_peak: number; short_blocks: number; short_teachers: number; hours_short: number; short: boolean; first_short_date: string | null };
type Week = { week_start: string; open_days: number; available_hours: number; min_adults: { needed_hours: number; available_hours: number; short_blocks: number }; scenarios: Record<string, Scenario> };
type Data = {
  today: string; weeks: Week[]; rooms: { id: number; name: string }[];
  alerts: { kind: string; severity: string; title: string; detail: string; suggestions?: { action: string; text: string }[] }[];
  skipped_leads: { lead_id: number; name: string; reason: string }[]; lead_count: number;
  overstaffing: { scenario: string; threshold_pct: number; min_weeks: number; findings: { first_week: string; weeks: number; excess_hours: number; excess_cents: number | null }[] };
};
const SCEN = [["confirmed", "Confirmed only"], ["expected", "Expected"], ["optimistic", "Optimistic"]] as const;

export default function Forecast() {
  const [d, setD] = useState<Data | null>(null);
  const [scen, setScen] = useState<string>("expected");
  const [error, setError] = useState("");
  useEffect(() => { api<Data>("/api/forecast").then(setD).catch((e) => setError((e as Error).message)); }, []);
  if (error) return <section><p className="error">{error}</p></section>;
  if (!d) return <section><p>Working out the next 12 weeks...</p></section>;
  const max = Math.max(1, ...d.weeks.flatMap((w) => [w.available_hours, w.scenarios.optimistic.needed_hours]));
  return (
    <>
      <section>
        <h2>Staffing forecast <small>{d.weeks.length} weeks from {d.today}</small></h2>
        <p>Teachers needed come from the children's weekly schedules, the ratios and the room rules. <b>Expected</b> adds families who have toured or are signing up, each counted by their chance of enrolling, from the start date they asked for ({d.lead_count} families included). <b>Optimistic</b> uses higher chances. The director, cook and office assistant are not counted toward ratios; the two-adult minimum is its own line below.</p>
        <AlertList alerts={d.alerts} />
        {d.skipped_leads.length > 0 && <p>Left out (add a start date and birth date or program to include them): {d.skipped_leads.map((s) => `${s.name} (${s.reason})`).join(", ")}.</p>}
      </section>
      <section>
        <h2>Teacher hours by week</h2>
        <table>
          <thead><tr><th>Week of</th><th className="num">Confirmed</th><th className="num">Expected</th><th className="num">Optimistic</th><th className="num">Available</th><th>Needed vs available (expected)</th><th>Status (expected)</th></tr></thead>
          <tbody>
            {d.weeks.map((w) => {
              const e = w.scenarios.expected;
              return (
                <tr key={w.week_start} className={e.short ? "overdue" : ""}>
                  <td>{w.week_start}{w.open_days < 5 ? ` (${w.open_days} open days)` : ""}</td>
                  <td className="num">{w.scenarios.confirmed.needed_hours}</td><td className="num">{e.needed_hours}</td><td className="num">{w.scenarios.optimistic.needed_hours}</td><td className="num">{w.available_hours}</td>
                  <td style={{ minWidth: 160 }}>
                    <Bar parts={[{ value: e.needed_hours, cls: e.short ? "d" : "a", title: "needed" }, { value: Math.max(0, max - e.needed_hours), cls: "", title: "" }]} />
                    <Bar parts={[{ value: w.available_hours, cls: "b", title: "available" }, { value: Math.max(0, max - w.available_hours), cls: "", title: "" }]} />
                  </td>
                  <td>{e.short ? `Short ${e.short_teachers} teacher${e.short_teachers === 1 ? "" : "s"}${e.hours_short ? `, ${e.hours_short} h` : ""}` : "Covered"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p>Hours are teacher hours needed to keep every room in ratio (breaks not added). Available is each teacher's open availability, capped at the weekly maximum.</p>
      </section>
      <section>
        <h2>By room, busiest time of each week</h2>
        <p>{SCEN.map(([k, name]) => <button key={k} className={scen === k ? "on" : ""} onClick={() => setScen(k)}>{name}</button>)}</p>
        <table>
          <thead><tr><th>Week of</th>{d.rooms.map((r) => <th key={r.id}>{r.name}<br /><small>children / teachers</small></th>)}</tr></thead>
          <tbody>
            {d.weeks.map((w) => (
              <tr key={w.week_start}>
                <td>{w.week_start}</td>
                {d.rooms.map((r) => { const v = w.scenarios[scen].rooms[String(r.id)]; return <td key={r.id}>{v ? `${v.children_peak} / ${v.required_peak}` : "-"}</td>; })}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>Minimum safe staffing (2 adults all day)</h2>
        <table>
          <thead><tr><th>Week of</th><th className="num">Adult hours needed</th><th className="num">Adult hours available</th><th>Status</th></tr></thead>
          <tbody>
            {d.weeks.map((w) => (
              <tr key={w.week_start}><td>{w.week_start}</td><td className="num">{w.min_adults.needed_hours}</td><td className="num">{w.min_adults.available_hours}</td><td>{w.min_adults.short_blocks ? `${w.min_adults.short_blocks} half-hours with fewer than 2 adults available` : "Covered"}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>Overstaffing check</h2>
        <p>Flags scheduled teacher hours more than {d.overstaffing.threshold_pct}% above what is needed ({d.overstaffing.scenario} scenario) for {d.overstaffing.min_weeks} weeks or more. Only weeks that already have a schedule can be checked.</p>
        {d.overstaffing.findings.length === 0 ? <p className="ok">No overstaffing found.</p> : d.overstaffing.findings.map((f) => <p key={f.first_week}>From {f.first_week}: {f.weeks} weeks, about {f.excess_hours} extra hours{f.excess_cents !== null ? `, about ${money(f.excess_cents)}` : ""}.</p>)}
      </section>
    </>
  );
}
