import { useEffect, useState } from "react";
import { api } from "./api";
import { Badge, label } from "./Common";
import { FinanceCards } from "./Finance";

type Alert = { kind: string; severity: string; title: string; detail: string; suggestions?: { action: string; text: string }[] };
type Data = {
  today: string;
  totals: { enrolled: number; capacity: number; waitlist: number };
  occupancy: { room: string; capacity: number; enrolled: number; open_places: number; occupancy_pct: number | null; waitlist: number }[];
  ratio: { date: string; schedule: string | null; rooms: { room: string; children: number; busiest_time?: string; required?: number; teachers: number | null; ratio_limit: number; children_per_teacher: number | null; status: string }[] };
  alerts: Alert[];
  hours: { week_start: string; needed_confirmed: number; needed_expected: number; needed_optimistic: number; scheduled: number | null; available: number; short: boolean }[];
  labor: { week_start: string; schedule: string | null; children: number; scheduled_hours: number; scheduled_cents: number; hours_per_child: number | null; cents_per_child: number | null }[];
  leads: {
    total: number; conversion_rate: number | null; tour_no_show_rate: number | null;
    funnel: { stage: string; count: number }[];
    by_source: Record<string, { leads: number; toured: number; enrolled: number; conversion: number | null }>;
    response: { avg_hours: number | null; median_hours: number | null; within_24h_pct: number | null; waiting_now: number; longest_wait_hours: number };
  };
  training: Record<string, number>;
  approvals: { time_off_and_availability: number; shift_swaps: number; emails_to_review: number };
  clock: { clocked_in_now: number; late_or_no_show: number; forgot_to_clock_out: number };
  schedules: { weeks: { week_start: string; status: string }[] };
};

export const money = (c: number | null | undefined) => (c === null || c === undefined ? "" : `$${(c / 100).toLocaleString(undefined, { maximumFractionDigits: 0 })}`);
const pct = (x: number | null) => (x === null ? "no data" : `${Math.round(x * 100)}%`);

export function Bar({ parts }: { parts: { value: number; cls: string; title: string }[] }) {
  const total = Math.max(1, ...[parts.reduce((a, p) => a + p.value, 0)]);
  return (
    <div className="bar" role="img" aria-label={parts.map((p) => `${p.title} ${p.value}`).join(", ")}>
      {parts.map((p, i) => <i key={i} className={p.cls} style={{ width: `${(100 * p.value) / total}%` }} title={`${p.title}: ${p.value}`} />)}
    </div>
  );
}

export function AlertList({ alerts }: { alerts: Alert[] }) {
  if (!alerts.length) return <p className="ok">No staffing alerts. The next 12 weeks look covered.</p>;
  return (
    <>
      {alerts.map((a, i) => (
        <div key={i} className={`alert ${a.severity}`}>
          <strong><Badge status={a.severity} /> {a.title}</strong>
          {a.detail}
          {a.suggestions && <ul>{a.suggestions.map((s) => <li key={s.action}>{s.text}</li>)}</ul>}
        </div>
      ))}
    </>
  );
}

export default function Dashboard({ goto, showMoney = false }: { goto: (tab: "forecast" | "reports" | "requests" | "training" | "schedule" | "timeclock" | "review" | "finance") => void; showMoney?: boolean }) {
  const [d, setD] = useState<Data | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Data>("/api/dashboard").then(setD).catch((e) => setError((e as Error).message)); }, []);
  if (error) return <section><p className="error">{error}</p></section>;
  if (!d) return <section><p>Loading the dashboard...</p></section>;
  const maxHours = Math.max(1, ...d.hours.map((h) => Math.max(h.needed_optimistic, h.available, h.scheduled ?? 0)));
  const urgent = d.alerts.filter((a) => a.severity === "urgent").length;
  const need = d.approvals.time_off_and_availability + d.approvals.shift_swaps + d.approvals.emails_to_review;
  return (
    <>
      <section>
        <h2>Dashboard <small>{d.today}</small></h2>
        <div className="tiles">
          <div className="tile"><b>{d.totals.enrolled} / {d.totals.capacity}</b><span>children enrolled / capacity</span></div>
          <div className="tile"><b>{d.totals.waitlist}</b><span>on the waitlist</span></div>
          <div className="tile"><b>{d.leads.total}</b><span>enquiries, last 90 days</span></div>
          <div className="tile"><b>{pct(d.leads.conversion_rate)}</b><span>enquiries enrolled</span></div>
          <div className="tile"><b>{d.leads.response.avg_hours ?? "-"} h</b><span>average first response</span></div>
          <div className="tile"><b className={urgent ? "error" : ""}>{urgent}</b><span>urgent staffing alerts</span></div>
          <div className="tile"><b>{need}</b><span>waiting for your approval</span></div>
          <div className="tile"><b>{d.clock.clocked_in_now}</b><span>clocked in now</span></div>
        </div>
      </section>

      {showMoney && (
        <>
          <FinanceCards />
          <p><button onClick={() => goto("finance")}>Open finance: revenue by child, expenses and payroll</button></p>
        </>
      )}

      <section>
        <h2>Staffing alerts <button onClick={() => goto("forecast")}>Open forecast</button></h2>
        <AlertList alerts={d.alerts.filter((a) => a.kind !== "no_schedule" && a.kind !== "leads_ignored").slice(0, 5)} />
        {d.schedules.weeks.some((w) => w.status !== "published") && (
          <p>Schedules: {d.schedules.weeks.map((w) => `week of ${w.week_start} ${w.status === "none" ? "not started" : w.status}`).join("; ")}. <button onClick={() => goto("schedule")}>Open schedule</button></p>
        )}
      </section>

      <div className="grid2">
        <section>
          <h2>Occupancy by room</h2>
          <table>
            <thead><tr><th>Room</th><th>Children</th><th>Fill</th><th>Open</th><th>Waitlist</th></tr></thead>
            <tbody>
              {d.occupancy.map((o) => (
                <tr key={o.room}>
                  <td>{o.room}</td><td>{o.enrolled} / {o.capacity}</td>
                  <td><Bar parts={[{ value: o.enrolled, cls: (o.occupancy_pct ?? 0) >= 90 ? "c" : "a", title: "enrolled" }, { value: o.open_places, cls: "", title: "open" }]} /> {o.occupancy_pct}%</td>
                  <td>{o.open_places}</td><td>{o.waitlist}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section>
          <h2>Children per teacher at the busiest time <small>{d.ratio.date}</small></h2>
          <table>
            <thead><tr><th>Room</th><th>Children</th><th>Teachers</th><th>Per teacher</th><th>Limit</th><th /></tr></thead>
            <tbody>
              {d.ratio.rooms.map((r) => (
                <tr key={r.room}>
                  <td>{r.room}</td><td>{r.children}{r.busiest_time ? ` at ${r.busiest_time}` : ""}</td>
                  <td>{r.teachers ?? "-"}{r.required !== undefined ? ` (need ${r.required})` : ""}</td>
                  <td>{r.children_per_teacher ?? "-"}</td><td>{r.ratio_limit}</td><td><Badge status={r.status} text={label(r.status)} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!d.ratio.schedule && <p>No schedule for this week yet, so teachers scheduled cannot be shown.</p>}
        </section>
      </div>

      <section>
        <h2>Teacher hours: needed, scheduled and available <button onClick={() => goto("forecast")}>Details</button></h2>
        <p className="legend"><span><i style={{ background: "#2e7d32" }} />needed (confirmed)</span><span><i style={{ background: "#1565c0" }} />needed (expected)</span><span><i style={{ background: "#b26a00" }} />scheduled</span><span><i style={{ background: "#546e7a" }} />available</span></p>
        <table>
          <thead><tr><th>Week of</th><th>Needed confirmed / expected / optimistic</th><th>Scheduled</th><th>Available</th><th>Chart</th></tr></thead>
          <tbody>
            {d.hours.map((h) => (
              <tr key={h.week_start} className={h.short ? "overdue" : ""}>
                <td>{h.week_start}</td><td>{h.needed_confirmed} / {h.needed_expected} / {h.needed_optimistic}</td>
                <td>{h.scheduled ?? "no schedule"}</td><td>{h.available}</td>
                <td style={{ minWidth: 180 }}>
                  <Bar parts={[{ value: h.needed_confirmed, cls: "b", title: "needed confirmed" }, { value: Math.max(0, h.needed_expected - h.needed_confirmed), cls: "a", title: "extra expected" }, { value: Math.max(0, maxHours - h.needed_expected), cls: "", title: "" }]} />
                  <Bar parts={[{ value: h.scheduled ?? 0, cls: "c", title: "scheduled" }, { value: Math.max(0, maxHours - (h.scheduled ?? 0)), cls: "", title: "" }]} />
                  <Bar parts={[{ value: h.available, cls: "e", title: "available" }, { value: Math.max(0, maxHours - h.available), cls: "", title: "" }]} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h2>Labor hours and cost per child</h2>
        <table>
          <thead><tr><th>Week of</th><th>Schedule</th><th>Children</th><th>Hours</th><th>Cost</th><th>Hours / child</th><th>Cost / child</th></tr></thead>
          <tbody>
            {d.labor.map((w) => (
              <tr key={w.week_start}>
                <td>{w.week_start}</td><td>{w.schedule ?? "none"}</td><td>{w.children}</td><td>{w.scheduled_hours}</td>
                <td>{w.scheduled_cents ? money(w.scheduled_cents) : ""}</td><td>{w.hours_per_child ?? ""}</td><td>{money(w.cents_per_child)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <div className="grid2">
        <section>
          <h2>Enquiry funnel <small>last 90 days</small></h2>
          <table><tbody>
            {d.leads.funnel.map((f) => (
              <tr key={f.stage}><td>{f.stage}</td><td className="num">{f.count}</td><td style={{ width: "50%" }}><Bar parts={[{ value: f.count, cls: "a", title: f.stage }, { value: Math.max(0, (d.leads.funnel[0]?.count ?? 0) - f.count), cls: "", title: "" }]} /></td></tr>
            ))}
          </tbody></table>
          <p>Tour no-show rate: {pct(d.leads.tour_no_show_rate)}.</p>
        </section>
        <section>
          <h2>Where enquiries come from</h2>
          <table>
            <thead><tr><th>Source</th><th className="num">Enquiries</th><th className="num">Toured</th><th className="num">Enrolled</th><th className="num">Rate</th></tr></thead>
            <tbody>
              {Object.entries(d.leads.by_source).map(([k, v]) => <tr key={k}><td>{label(k)}</td><td className="num">{v.leads}</td><td className="num">{v.toured}</td><td className="num">{v.enrolled}</td><td className="num">{pct(v.conversion)}</td></tr>)}
            </tbody>
          </table>
        </section>
        <section>
          <h2>Response time</h2>
          <p>{d.leads.response.avg_hours === null ? "No first responses recorded yet in this period." : `Average ${d.leads.response.avg_hours} hours; middle value ${d.leads.response.median_hours} hours; ${d.leads.response.within_24h_pct}% answered within 24 hours.`}</p>
          <p className={d.leads.response.waiting_now ? "error" : ""}>{d.leads.response.waiting_now} new enquiries are still waiting for a first reply{d.leads.response.waiting_now ? ` (longest ${d.leads.response.longest_wait_hours} hours)` : ""}.</p>
        </section>
        <section>
          <h2>Team and records</h2>
          <p>
            <Badge status="current" text={`${d.training.current} current`} /> <Badge status="expiring" text={`${d.training.expiring} expiring`} />{" "}
            <Badge status="expired" text={`${d.training.expired} expired`} /> <Badge status="missing" text={`${d.training.missing} missing`} />{" "}
            <button onClick={() => goto("training")}>Open training</button>
          </p>
          <p>Waiting for you: {d.approvals.time_off_and_availability} requests, {d.approvals.shift_swaps} shift swaps, {d.approvals.emails_to_review} emails to read. <button onClick={() => goto("requests")}>Requests</button> <button onClick={() => goto("review")}>Email review</button></p>
          <p>Time clock today: {d.clock.clocked_in_now} in, {d.clock.late_or_no_show} late or not in, {d.clock.forgot_to_clock_out} forgot to clock out. <button onClick={() => goto("timeclock")}>Time clock</button></p>
        </section>
      </div>
    </>
  );
}
