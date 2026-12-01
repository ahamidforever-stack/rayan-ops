import { useEffect, useState } from "react";
import { api, User } from "./api";
import { Badge } from "./Common";

type BoardRow = { user_id: number; name: string; status: string; flags: string[]; shift: string | null; first_in: string | null; worked_minutes: number; has_pin: boolean; has_badge: boolean };
type Entry = { id: number; user_id: number; name: string; clock_in: string; clock_out: string | null; minutes: number; edited: boolean; edit_reason: string | null; source: string };
type HoursRow = { user_id: number; name: string; regular_hours: number; overtime_hours: number; total_hours: number; rate_cents: number | null; gross_cents: number | null; open_entries: number; edited_entries: number };
type Hours = { start: string; end: string; total_cents: number; missing_rate: string[]; overtime_after_hours: number; rows: HoursRow[] };
type Kiosk = { id: number; name: string; active: boolean; last_seen_at: string | null };
type Person = { user_id: number; name: string; clock_required: boolean; has_pin: boolean; has_badge: boolean };

const money = (c: number | null) => (c === null ? "no rate" : `$${(c / 100).toFixed(2)}`);
const hm = (m: number) => `${Math.floor(m / 60)}h ${m % 60}m`;
const local = (iso: string | null) => (iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "still in");
const toInput = (iso: string | null) => { if (!iso) return ""; const d = new Date(iso); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };
const today = () => new Date().toLocaleDateString("en-CA");
const LABEL: Record<string, string> = { in: "In now", in_late: "In (late)", done: "Done", done_late: "Done (was late)", no_punch: "Not in yet", scheduled_later: "Later today", not_scheduled: "Not scheduled" };

export default function TimeClock({ user }: { user: User }) {
  const [board, setBoard] = useState<BoardRow[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [hours, setHours] = useState<Hours | null>(null);
  const [range, setRange] = useState({ start: "", end: "" });
  const [sheet, setSheet] = useState({ user_id: "", start: today(), end: today() });
  const [entries, setEntries] = useState<Entry[]>([]);
  const [edit, setEdit] = useState<{ id?: number; user_id: number; clock_in: string; clock_out: string; reason: string } | null>(null);
  const [day, setDay] = useState<{ user_id: number; date: string; hours: string; reason: string } | null>(null);
  const [kiosks, setKiosks] = useState<Kiosk[]>([]);
  const [newKiosk, setNewKiosk] = useState("");
  const [shown, setShown] = useState("");
  const [badge, setBadge] = useState<{ name: string; image: string } | null>(null);
  const corrector = ["director", "office_assistant"].includes(user.role);
  const director = ["admin", "director"].includes(user.role);
  const fail = (e: unknown) => { setErr((e as Error).message); setMsg(""); };

  const loadBoard = () => api<{ rows: BoardRow[] }>("/api/timeclock/board").then((r) => setBoard(r.rows)).catch(fail);
  const loadHours = (r = range) => api<Hours>(`/api/timeclock/hours${r.start && r.end ? `?start=${r.start}&end=${r.end}` : ""}`).then((h) => { setHours(h); setRange({ start: h.start, end: h.end }); }).catch(fail);
  const loadKiosks = () => director && api<Kiosk[]>("/api/kiosks").then(setKiosks);
  const loadSheet = () => api<Entry[]>(`/api/timeclock/entries?start=${sheet.start}&end=${sheet.end}${sheet.user_id ? `&user_id=${sheet.user_id}` : ""}`).then(setEntries).catch(fail);
  useEffect(() => { loadBoard(); loadHours({ start: "", end: "" }); loadSheet(); loadKiosks(); api<Person[]>("/api/staff").then(setPeople); }, []);

  async function save() {
    if (!edit) return;
    setErr("");
    const body = { user_id: edit.user_id, clock_in: new Date(edit.clock_in).toISOString(), clock_out: edit.clock_out ? new Date(edit.clock_out).toISOString() : null, reason: edit.reason };
    try {
      if (edit.id) await api(`/api/timeclock/entries/${edit.id}`, "PUT", body); else await api("/api/timeclock/entries", "POST", body);
      setEdit(null); setMsg("Saved and logged."); loadSheet(); loadBoard(); loadHours();
    } catch (e) { fail(e); }
  }
  async function saveDay() {
    if (!day) return;
    setErr("");
    try {
      const r = await api<{ hours_before: number; hours_after: number }>("/api/timeclock/day-hours", "POST", { ...day, hours: Number(day.hours) });
      setDay(null); setMsg(`Hours changed from ${r.hours_before} to ${r.hours_after} and logged.`); loadSheet(); loadBoard(); loadHours();
    } catch (e) { fail(e); }
  }
  async function voidEntry(e: Entry) {
    const reason = window.prompt("Why is this entry being removed?");
    if (!reason) return;
    try { await api(`/api/timeclock/entries/${e.id}/void`, "POST", { reason }); setMsg("Entry removed and logged."); loadSheet(); loadHours(); } catch (x) { fail(x); }
  }
  async function pin(p: Person) {
    try { const r = await api<{ pin: string }>(`/api/staff/${p.user_id}/pin`, "POST", {}); setShown(`PIN for ${p.name}: ${r.pin} (shown once, tell them privately)`); api<Person[]>("/api/staff").then(setPeople); } catch (e) { fail(e); }
  }
  async function makeBadge(p: Person) {
    try { const r = await api<{ image: string; name: string }>(`/api/staff/${p.user_id}/badge`, "POST"); setBadge({ name: r.name, image: r.image }); api<Person[]>("/api/staff").then(setPeople); } catch (e) { fail(e); }
  }
  async function addKiosk() {
    try { const r = await api<{ token: string }>("/api/kiosks", "POST", { name: newKiosk }); setShown(`Tablet code (shown once): ${r.token}`); setNewKiosk(""); loadKiosks(); } catch (e) { fail(e); }
  }

  return (
    <section>
      <h2>Time clock</h2>
      <p className="ok">{msg}</p><p className="error">{err}</p>
      <h3>Today</h3>
      <p><button onClick={loadBoard}>Refresh</button></p>
      <table>
        <thead><tr><th>Name</th><th>Shift</th><th>Status</th><th>First in</th><th>Worked</th><th /></tr></thead>
        <tbody>{board.map((r) => (
          <tr key={r.user_id}><td>{r.name}</td><td>{r.shift ?? "none"}</td>
            <td><Badge status={r.status} text={LABEL[r.status] ?? r.status} /> {r.flags.includes("missing_clock_out") && <Badge status="flag" text="missing clock-out" />}</td>
            <td>{local(r.first_in)}</td><td>{hm(r.worked_minutes)}</td><td /></tr>
        ))}</tbody>
      </table>

      <h3>Hours and pay</h3>
      <label>From <input type="date" value={range.start} onChange={(e) => setRange({ ...range, start: e.target.value })} /></label>{" "}
      <label>To <input type="date" value={range.end} onChange={(e) => setRange({ ...range, end: e.target.value })} /></label>{" "}
      <button onClick={() => loadHours()}>Show</button>{" "}
      {hours && <><a href={`/api/timeclock/payroll.csv?start=${hours.start}&end=${hours.end}`}>Download payroll CSV</a> | <a href={`/api/timeclock/payroll.csv?format=gusto&start=${hours.start}&end=${hours.end}`}>Download for Gusto (names and hours)</a></>}
      {hours && (
        <>
          <p>Overtime applies after {hours.overtime_after_hours} hours in a Monday to Sunday week. Total pay for this period: <strong>{money(hours.total_cents)}</strong>. {hours.missing_rate.length > 0 && <span className="error">No pay rate for: {hours.missing_rate.join(", ")}.</span>}</p>
          <table>
            <thead><tr><th>Name</th><th>Regular</th><th>Overtime</th><th>Total</th><th>Rate</th><th>Pay</th><th>Notes</th></tr></thead>
            <tbody>{hours.rows.map((r) => (
              <tr key={r.user_id}><td>{r.name}</td><td>{r.regular_hours}</td><td className={r.overtime_hours ? "error" : ""}>{r.overtime_hours}</td><td>{r.total_hours}</td>
                <td>{money(r.rate_cents)}</td><td>{money(r.gross_cents)}</td>
                <td>{r.open_entries > 0 && "has an open clock-in. "}{r.edited_entries > 0 && `${r.edited_entries} corrected`}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}

      <h3>Timesheets and corrections</h3>
      <label>Person <select value={sheet.user_id} onChange={(e) => setSheet({ ...sheet, user_id: e.target.value })}><option value="">Everyone</option>{people.filter((p) => p.clock_required).map((p) => <option key={p.user_id} value={p.user_id}>{p.name}</option>)}</select></label>{" "}
      <label>From <input type="date" value={sheet.start} onChange={(e) => setSheet({ ...sheet, start: e.target.value })} /></label>{" "}
      <label>To <input type="date" value={sheet.end} onChange={(e) => setSheet({ ...sheet, end: e.target.value })} /></label>{" "}
      <button onClick={loadSheet}>Show</button>{" "}
      {corrector && <button onClick={() => setDay({ user_id: Number(sheet.user_id) || (people.find((p) => p.clock_required)?.user_id ?? 0), date: today(), hours: "8", reason: "" })}>Set hours for a day</button>}{" "}
      {corrector && <button onClick={() => setEdit({ user_id: Number(sheet.user_id) || (people[0]?.user_id ?? 0), clock_in: "", clock_out: "", reason: "" })}>Add a missed entry</button>}
      <table>
        <thead><tr><th>Name</th><th>In</th><th>Out</th><th>Length</th><th>Note</th><th /></tr></thead>
        <tbody>{entries.map((e) => (
          <tr key={e.id}><td>{e.name}</td><td>{local(e.clock_in)}</td><td>{local(e.clock_out)}</td><td>{hm(e.minutes)}</td>
            <td>{e.edited ? `corrected: ${e.edit_reason}` : e.source}</td>
            <td>{corrector && <><button onClick={() => setEdit({ id: e.id, user_id: e.user_id, clock_in: toInput(e.clock_in), clock_out: toInput(e.clock_out), reason: "" })}>Correct</button> <button onClick={() => voidEntry(e)}>Remove</button></>}</td></tr>
        ))}</tbody>
      </table>
      {!corrector && <p>Only the director or office assistant can correct time records.</p>}
      {day && (
        <div className="panel">
          <h3>Set total hours for one day</h3>
          <p>Use this when someone forgot to clock in or out. It replaces that person's punches for the day with one entry of the hours you enter. The old punches are kept, marked removed.</p>
          <label>Person <select value={day.user_id} onChange={(e) => setDay({ ...day, user_id: Number(e.target.value) })}>{people.filter((p) => p.clock_required).map((p) => <option key={p.user_id} value={p.user_id}>{p.name}</option>)}</select></label>{" "}
          <label>Day <input type="date" value={day.date} onChange={(e) => setDay({ ...day, date: e.target.value })} /></label>{" "}
          <label>Hours worked <input type="number" min={0} max={16} step={0.25} value={day.hours} onChange={(e) => setDay({ ...day, hours: e.target.value })} /></label>{" "}
          <label>Reason (required) <input value={day.reason} onChange={(e) => setDay({ ...day, reason: e.target.value })} /></label>
          <p><button onClick={saveDay}>Save hours</button> <button onClick={() => setDay(null)}>Cancel</button></p>
        </div>
      )}
      {edit && (
        <div className="panel">
          <h3>{edit.id ? "Correct entry" : "Add entry"}</h3>
          {!edit.id && <label>Person <select value={edit.user_id} onChange={(e) => setEdit({ ...edit, user_id: Number(e.target.value) })}>{people.filter((p) => p.clock_required).map((p) => <option key={p.user_id} value={p.user_id}>{p.name}</option>)}</select></label>}{" "}
          <label>In <input type="datetime-local" value={edit.clock_in} onChange={(e) => setEdit({ ...edit, clock_in: e.target.value })} /></label>{" "}
          <label>Out <input type="datetime-local" value={edit.clock_out} onChange={(e) => setEdit({ ...edit, clock_out: e.target.value })} /></label>{" "}
          <label>Reason (required) <input value={edit.reason} onChange={(e) => setEdit({ ...edit, reason: e.target.value })} /></label>
          <p><button onClick={save}>Save</button> <button onClick={() => setEdit(null)}>Cancel</button></p>
          <p>Every change is recorded with who made it and why. Nothing is ever deleted.</p>
        </div>
      )}

      <h3>Tablets, PINs and badges</h3>
      {shown && <p className="ok"><code>{shown}</code></p>}
      {director && (
        <>
          <p>Open <code>/kiosk</code> on the front-desk tablet and enter a tablet code once.</p>
          <input value={newKiosk} onChange={(e) => setNewKiosk(e.target.value)} placeholder="Tablet name, e.g. Front desk" /> <button disabled={!newKiosk} onClick={addKiosk}>Create tablet code</button>
          <ul>{kiosks.map((k) => <li key={k.id}>{k.name} {k.active ? "" : "(off)"} last used {local(k.last_seen_at)} {k.active && <button onClick={async () => { await api(`/api/kiosks/${k.id}`, "DELETE"); loadKiosks(); }}>Turn off</button>}</li>)}</ul>
        </>
      )}
      <table>
        <thead><tr><th>Name</th><th>Clocks in</th><th>PIN</th><th>Badge</th></tr></thead>
        <tbody>{people.map((p) => (
          <tr key={p.user_id}><td>{p.name}</td>
            <td>{p.clock_required ? "Yes" : "No (salaried)"}{director && <> <button onClick={async () => { await api(`/api/staff/${p.user_id}/clock-required`, "PUT", { clock_required: !p.clock_required }); api<Person[]>("/api/staff").then(setPeople); }}>Change</button></>}</td>
            <td>{p.clock_required && <button onClick={() => pin(p)}>{p.has_pin ? "New PIN" : "Create PIN"}</button>}</td>
            <td>{p.clock_required && <button onClick={() => makeBadge(p)}>{p.has_badge ? "New badge" : "Create badge"}</button>}</td></tr>
        ))}</tbody>
      </table>
      {badge && (
        <div className="panel">
          <h3>Badge for {badge.name}</h3>
          <img src={badge.image} alt={`QR badge for ${badge.name}`} width={200} />
          <p>Print this page now (Ctrl+P). The code is not stored and cannot be shown again; making a new badge cancels the old one.</p>
          <button onClick={() => window.print()}>Print</button> <button onClick={() => setBadge(null)}>Close</button>
        </div>
      )}
    </section>
  );
}
