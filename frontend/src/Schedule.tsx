import { useEffect, useState } from "react";
import { api, DAYS, Room, User } from "./api";
import { Badge } from "./Common";

type Shift = {
  id: number; user_id: number; user: string; date: string; start: string; end: string;
  break_start: string | null; break_end: string | null; room_id: number | null; label: string | null;
  paid_hours: number; source: string; locked: boolean; status: string; confirmed: boolean;
};
type Suggestion = { user_id: number; name: string; hours_this_week: number };
type Issue = {
  kind: string; severity: "error" | "warning"; date: string; message: string; suggestions: Suggestion[];
};
type Detail = {
  id: number; week_start: string; status: string; solver_status: string | null; shifts: Shift[];
  issues: Issue[]; errors: number; warnings: number;
  hours: { user_id: number; name: string; hours: number; cap: number | null }[];
  staff: { user_id: number; name: string; job_title: string; is_teacher: boolean; has_pattern: boolean }[];
};
type Item = { id: number; week_start: string; status: string };
type Cost = { total_cents: number; by_day: { date: string; cents: number }[]; by_person: { name: string; hours: number; cents: number }[]; missing_rate: string[] };
type Cand = { user_id: number; name: string; job_title: string; hours_this_week: number; headroom: number; phone: string | null };

const money = (c: number) => `$${(c / 100).toFixed(2)}`;
const nextMonday = () => {
  const d = new Date();
  d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
  return d.toISOString().slice(0, 10);
};
const addDays = (iso: string, n: number) => {
  const d = new Date(iso + "T12:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
};

export default function Schedule(_props: { user: User }) {
  const [list, setList] = useState<Item[]>([]);
  const [d, setD] = useState<Detail | null>(null);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [msg, setMsg] = useState("");
  const [week, setWeek] = useState(nextMonday());
  const [edit, setEdit] = useState<Partial<Shift> | null>(null);
  const [cost, setCost] = useState<Cost | null>(null);
  const [callout, setCallout] = useState<{ shift: Shift; candidates: Cand[] } | null>(null);
  const [busy, setBusy] = useState(false);

  const loadList = () => api<Item[]>("/api/schedules").then(setList);
  useEffect(() => {
    loadList();
    api<{ rooms: Room[] }>("/api/rooms").then((r) => setRooms(r.rooms));
  }, []);
  const roomName = (id: number | null) => rooms.find((r) => r.id === id)?.name ?? "";
  const open = async (id: number) => {
    setD(await api<Detail>(`/api/schedules/${id}`));
    setCost(null);
    setCallout(null);
  };
  const run = async (fn: () => Promise<Detail | void>, ok = "") => {
    setBusy(true);
    try {
      const r = await fn();
      if (r) setD(r);
      setMsg(ok);
      loadList();
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  };

  const create = () => run(async () => api<Detail>("/api/schedules", "POST", { week_start: week }), "Week created. Press Build schedule.");
  const solve = () => d && run(() => api<Detail>(`/api/schedules/${d.id}/solve`, "POST"), "Schedule built. Check the problems list below.");
  const publish = () => {
    if (!d) return;
    const ack = d.errors > 0;
    if (ack && !window.confirm(`${d.errors} problem(s) remain. Publish anyway and email everyone?`)) return;
    run(() => api<Detail>(`/api/schedules/${d.id}/publish`, "POST", { acknowledge_errors: ack }), "Published. Staff were emailed their shifts with a calendar file.");
  };
  async function saveShift() {
    if (!d || !edit) return;
    const body = {
      user_id: edit.user_id, date: edit.date, start: edit.start, end: edit.end,
      break_start: edit.break_start || null, break_end: edit.break_end || null, room_id: edit.room_id || null, label: "custom",
    };
    await run(() => (edit.id ? api<Detail>(`/api/shifts/${edit.id}`, "PUT", body) : api<Detail>(`/api/schedules/${d.id}/shifts`, "POST", body)), "Saved.");
    setEdit(null);
  }
  const remove = (id: number) => run(() => api<Detail>(`/api/shifts/${id}`, "DELETE"), "Shift removed.");
  async function showCallout(s: Shift) { setCallout(await api(`/api/shifts/${s.id}/callout`)); }
  const doCallout = (s: Shift, repl: number | null) =>
    run(() => api<Detail>(`/api/shifts/${s.id}/call-out`, "POST", { replacement_user_id: repl }), "Marked as called out.").then(() => setCallout(null));

  const days = d ? [0, 1, 2, 3, 4].map((n) => addDays(d.week_start, n)) : [];
  const people = d ? Array.from(new Map(d.shifts.map((s) => [s.user_id, s.user])).entries()) : [];
  const published = d?.status === "published";

  return (
    <section>
      <h2>Schedule</h2>
      <p className="ok">{msg}</p>
      <div>
        <label>Week starting (Monday) <input type="date" value={week} onChange={(e) => setWeek(e.target.value)} /></label>{" "}
        <button onClick={create} disabled={busy}>Create week</button>
      </div>
      <p>
        {list.map((s) => (
          <button key={s.id} onClick={() => open(s.id)}>{s.week_start} {s.status === "published" ? "(published)" : "(draft)"}</button>
        ))}
      </p>
      {d && (
        <>
          <h3>Week of {d.week_start} <Badge status={published ? "approved" : "pending"} text={d.status} /></h3>
          <p>
            {!published && <button onClick={solve} disabled={busy}>{busy ? "Working..." : "Build schedule"}</button>}{" "}
            {!published && <button onClick={() => setEdit({ date: d.week_start, start: "08:00", end: "16:00" })}>Add a shift</button>}{" "}
            {!published && <button onClick={publish} disabled={busy}>Approve and publish</button>}{" "}
            <button onClick={async () => setCost(await api<Cost>(`/api/schedules/${d.id}/cost`))}>Labor cost</button>
          </p>
          <p>
            {d.errors} problem(s), {d.warnings} warning(s). {d.solver_status && `Solver: ${d.solver_status}.`}
          </p>
          <table>
            <thead><tr><th>Staff</th>{days.map((x, n) => <th key={x}>{DAYS[n]} {x.slice(5)}</th>)}<th>Hours</th></tr></thead>
            <tbody>
              {people.map(([uid, name]) => {
                const h = d.hours.find((x) => x.user_id === uid);
                return (
                  <tr key={uid}>
                    <td>{name}</td>
                    {days.map((day) => (
                      <td key={day}>
                        {d.shifts.filter((s) => s.user_id === uid && s.date === day).map((s) => (
                          <div key={s.id} className={s.status === "called_out" ? "error" : ""}>
                            {s.start}-{s.end} {roomName(s.room_id)} {s.status === "called_out" && "(called out)"}
                            {s.confirmed && <Badge status="approved" text="confirmed" />}
                            {!published && <> <button onClick={() => setEdit(s)}>Edit</button> <button onClick={() => remove(s.id)}>Remove</button></>}
                            {published && s.status === "scheduled" && <> <button onClick={() => showCallout(s)}>Call out</button></>}
                          </div>
                        ))}
                      </td>
                    ))}
                    <td className={h && h.cap && h.hours > h.cap ? "error" : ""}>{h?.hours ?? 0}{h?.cap ? ` / ${h.cap}` : ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>Sign-in sheets: {days.map((x, n) => <span key={x}><a href={`/api/schedules/${d.id}/signin.pdf?date=${x}`} target="_blank" rel="noreferrer">{DAYS[n]}</a>{" "}</span>)}</p>
          <h3>Problems and warnings</h3>
          {d.issues.length === 0 ? <p className="ok">No problems. Ratios, minimum adults, hours, breaks and lead teachers are covered.</p> : (
            <ul>
              {d.issues.map((i, n) => (
                <li key={n}>
                  <Badge status={i.severity === "error" ? "expired" : "expiring"} text={i.severity} /> {i.message}
                  {i.suggestions.length > 0 && <div>Could cover (fewest hours first): {i.suggestions.map((s) => `${s.name} (${s.hours_this_week}h)`).join(", ")}</div>}
                </li>
              ))}
            </ul>
          )}
          {cost && (
            <div className="panel">
              <h3>Labor cost: {money(cost.total_cents)}</h3>
              {cost.missing_rate.length > 0 && <p className="error">No pay rate on file for: {cost.missing_rate.join(", ")}</p>}
              <table>
                <tbody>
                  {cost.by_day.map((x) => <tr key={x.date}><td>{x.date}</td><td>{money(x.cents)}</td></tr>)}
                  {cost.by_person.map((x) => <tr key={x.name}><td>{x.name}</td><td>{x.hours}h</td><td>{money(x.cents)}</td></tr>)}
                </tbody>
              </table>
            </div>
          )}
          {callout && (
            <div className="panel">
              <h3>Call-out for {callout.shift.user} on {callout.shift.date}</h3>
              <p>People who could cover, fewest hours first:</p>
              <table>
                <tbody>
                  {callout.candidates.map((c) => (
                    <tr key={c.user_id}><td>{c.name}</td><td>{c.job_title}</td><td>{c.hours_this_week}h this week</td><td>{c.phone ?? "no phone on file"}</td>
                      <td><button onClick={() => doCallout(callout.shift, c.user_id)}>Use {c.name}</button></td></tr>
                  ))}
                </tbody>
              </table>
              <button onClick={() => doCallout(callout.shift, null)}>Mark called out, no replacement yet</button>{" "}
              <button onClick={() => setCallout(null)}>Close</button>
            </div>
          )}
          {edit && (
            <div className="panel">
              <h3>{edit.id ? "Edit shift" : "New shift"}</h3>
              <label>Person <select value={edit.user_id ?? ""} onChange={(e) => setEdit({ ...edit, user_id: Number(e.target.value) })}>
                <option value="">Choose</option>
                {d.staff.map((s) => <option key={s.user_id} value={s.user_id}>{s.name}</option>)}
              </select></label>{" "}
              <label>Day <input type="date" value={edit.date ?? ""} onChange={(e) => setEdit({ ...edit, date: e.target.value })} /></label>{" "}
              <label>Start <input type="time" value={edit.start ?? ""} onChange={(e) => setEdit({ ...edit, start: e.target.value })} /></label>{" "}
              <label>End <input type="time" value={edit.end ?? ""} onChange={(e) => setEdit({ ...edit, end: e.target.value })} /></label>{" "}
              <label>Break <input type="time" value={edit.break_start ?? ""} onChange={(e) => setEdit({ ...edit, break_start: e.target.value })} /></label> to{" "}
              <input type="time" aria-label="Break end" value={edit.break_end ?? ""} onChange={(e) => setEdit({ ...edit, break_end: e.target.value })} />{" "}
              <label>Room <select value={edit.room_id ?? ""} onChange={(e) => setEdit({ ...edit, room_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">None (office, kitchen)</option>
                {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select></label>
              <p><button onClick={saveShift}>Save shift</button> <button onClick={() => setEdit(null)}>Cancel</button></p>
              <p>Warnings update as soon as you save.</p>
            </div>
          )}
        </>
      )}
    </section>
  );
}
