import { useEffect, useState } from "react";
import { api } from "./api";

type Room = { id: number; name: string };
type WaitRow = { lead_id: number; room_id: number; position: number; parent_name: string; offer_sent_at: string | null };
type Sheet = { id: number; name: string; start_date: string; end_date: string; body: string; discount_note: string };
type Task = { id: number; lead_id: number; parent_name: string; title: string; assigned_to: string | null; due_date: string | null };
type Report = {
  total: number; by_status: Record<string, number>; by_source: Record<string, { leads: number; enrolled: number }>;
  lost_reasons: Record<string, number>; conversion_rate: number | null;
  avg_hours_to_first_response: number | null; tour_no_show_rate: number | null;
};
const label = (s: string) => s.replace(/_/g, " ");
const pct = (n: number | null) => (n === null ? "no data yet" : `${Math.round(n * 1000) / 10}%`);

export function Waitlist() {
  const [rows, setRows] = useState<WaitRow[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [msg, setMsg] = useState("");
  const load = () => api<WaitRow[]>("/api/waitlist").then(setRows);
  useEffect(() => {
    load();
    api<{ rooms: Room[] }>("/api/rooms").then((r) => setRooms(r.rooms));
  }, []);
  async function move(room: number, idx: number, dir: -1 | 1) {
    const ids = rows.filter((r) => r.room_id === room).map((r) => r.lead_id);
    [ids[idx], ids[idx + dir]] = [ids[idx + dir], ids[idx]];
    try {
      await api("/api/waitlist/order", "PUT", { room_id: room, lead_ids: ids });
      load();
    } catch (e) { setMsg((e as Error).message); }
  }
  async function offer(id: number) {
    try {
      await api(`/api/waitlist/${id}/offer`, "POST");
      setMsg("Spot offer queued");
      load();
    } catch (e) { setMsg((e as Error).message); }
  }
  return (
    <section>
      <h2>Waitlist</h2>
      <p className="ok">{msg}</p>
      {rooms.map((room) => {
        const list = rows.filter((r) => r.room_id === room.id);
        if (!list.length) return null;
        return (
          <div key={room.id}>
            <h3>{room.name}</h3>
            <table>
              <thead><tr><th>#</th><th>Family</th><th>Offer</th><th /></tr></thead>
              <tbody>
                {list.map((r, i) => (
                  <tr key={r.lead_id}>
                    <td>{i + 1}</td><td>{r.parent_name}</td>
                    <td>{r.offer_sent_at ? `sent ${new Date(r.offer_sent_at).toLocaleDateString()}` : ""}</td>
                    <td>
                      <button disabled={i === 0} onClick={() => move(room.id, i, -1)}>Up</button>{" "}
                      <button disabled={i === list.length - 1} onClick={() => move(room.id, i, 1)}>Down</button>{" "}
                      <button onClick={() => offer(r.lead_id)}>Offer spot</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
      {!rows.length && <p>No families on the waitlist.</p>}
    </section>
  );
}

export function RateSheets() {
  const empty = { name: "", start_date: "", end_date: "", body: "", discount_note: "" };
  const [sheets, setSheets] = useState<Sheet[]>([]);
  const [f, setF] = useState(empty);
  const [editing, setEditing] = useState<number | null>(null);
  const [error, setError] = useState("");
  const load = () => api<Sheet[]>("/api/rate-sheets").then(setSheets);
  useEffect(() => { load(); }, []);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (editing) await api(`/api/rate-sheets/${editing}`, "PUT", f);
      else await api("/api/rate-sheets", "POST", f);
      setF(empty); setEditing(null); load();
    } catch (err) { setError((err as Error).message); }
  }
  const today = new Date().toISOString().slice(0, 10);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <section>
      <h2>Rate sheets</h2>
      <p>The current sheet is quoted in the post-tour email. Reminders go to the director and office before a sheet ends.</p>
      <table>
        <thead><tr><th>Name</th><th>From</th><th>To</th><th /></tr></thead>
        <tbody>
          {sheets.map((s) => (
            <tr key={s.id}>
              <td>{s.name} {s.start_date <= today && today <= s.end_date && <strong>(current)</strong>}</td>
              <td>{s.start_date}</td><td>{s.end_date}</td>
              <td><button onClick={() => { setEditing(s.id); setF({ name: s.name, start_date: s.start_date, end_date: s.end_date, body: s.body, discount_note: s.discount_note }); }}>Edit</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>{editing ? "Edit rate sheet" : "Add rate sheet"}</h3>
      <form onSubmit={save} className="stack">
        <input value={f.name} onChange={set("name")} placeholder="Name (for example 2027 rates)" required />
        <label>Starts <input type="date" value={f.start_date} onChange={set("start_date")} required /></label>
        <label>Ends <input type="date" value={f.end_date} onChange={set("end_date")} required /></label>
        <textarea rows={8} value={f.body} onChange={set("body")} placeholder="Rates exactly as families should see them in the email" required />
        <input value={f.discount_note} onChange={set("discount_note")} placeholder="Discount note (optional)" />
        <div><button>{editing ? "Save changes" : "Add"}</button>{editing && <button type="button" onClick={() => { setEditing(null); setF(empty); }}>Cancel</button>}</div>
        <p className="error">{error}</p>
      </form>
    </section>
  );
}

export function Reports() {
  const [r, setR] = useState<Report | null>(null);
  useEffect(() => { api<Report>("/api/reports/leads").then(setR); }, []);
  if (!r) return null;
  return (
    <section>
      <h2>Lead reports</h2>
      <p>{r.total} leads (history-only leads are not counted). Conversion to active: {pct(r.conversion_rate)}. Tour no-show rate: {pct(r.tour_no_show_rate)}. Average time to first response: {r.avg_hours_to_first_response === null ? "no data yet" : `${r.avg_hours_to_first_response} hours`}.</p>
      <h3>By status</h3>
      <table><tbody>{Object.entries(r.by_status).map(([k, v]) => <tr key={k}><td>{label(k)}</td><td>{v}</td></tr>)}</tbody></table>
      <h3>By source</h3>
      <table>
        <thead><tr><th>Source</th><th>Leads</th><th>Enrolled</th></tr></thead>
        <tbody>{Object.entries(r.by_source).map(([k, v]) => <tr key={k}><td>{label(k)}</td><td>{v.leads}</td><td>{v.enrolled}</td></tr>)}</tbody>
      </table>
      <h3>Why families did not enroll</h3>
      {Object.keys(r.lost_reasons).length ? (
        <table><tbody>{Object.entries(r.lost_reasons).map(([k, v]) => <tr key={k}><td>{label(k)}</td><td>{v}</td></tr>)}</tbody></table>
      ) : <p>None recorded yet.</p>}
    </section>
  );
}

export function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [mine, setMine] = useState(false);
  const load = () => api<Task[]>(`/api/tasks?mine=${mine}`).then(setTasks);
  useEffect(() => { load(); }, [mine]);
  const today = new Date().toISOString().slice(0, 10);
  return (
    <section>
      <h2>Tasks</h2>
      <label><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only mine</label>
      <table>
        <thead><tr><th>Due</th><th>Task</th><th>Family</th><th>Assigned to</th><th /></tr></thead>
        <tbody>
          {tasks.map((t) => (
            <tr key={t.id} className={t.due_date && t.due_date < today ? "overdue" : ""}>
              <td>{t.due_date ?? ""}</td><td>{t.title}</td><td>{t.parent_name}</td><td>{t.assigned_to ?? "Unassigned"}</td>
              <td><button onClick={async () => { await api(`/api/tasks/${t.id}/done`, "POST"); load(); }}>Done</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {!tasks.length && <p>No open tasks.</p>}
    </section>
  );
}
