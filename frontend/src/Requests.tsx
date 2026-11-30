import { useEffect, useState } from "react";
import { api, DAYS, Profile, Req, Window } from "./api";
import { Badge, TrainingList } from "./Common";

export function WeeklyEditor({ initial, onSubmit, button }: { initial: Window[]; onSubmit: (w: Window[]) => void; button: string }) {
  const [rows, setRows] = useState<Window[]>(initial);
  useEffect(() => setRows(initial), [initial]);
  const upd = (i: number, k: keyof Window, v: string | number) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  return (
    <div>
      {rows.map((r, i) => (
        <div key={i}>
          <select aria-label="Day of the week" value={r.weekday} onChange={(e) => upd(i, "weekday", Number(e.target.value))}>
            {DAYS.map((d, n) => <option key={d} value={n}>{d}</option>)}
          </select>{" "}
          <input type="time" aria-label="Available from" value={r.start} onChange={(e) => upd(i, "start", e.target.value)} /> to{" "}
          <input type="time" aria-label="Available until" value={r.end} onChange={(e) => upd(i, "end", e.target.value)} />{" "}
          <button type="button" onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</button>
        </div>
      ))}
      <button type="button" onClick={() => setRows([...rows, { weekday: 0, start: "07:00", end: "15:00" }])}>Add a block</button>{" "}
      <button type="button" onClick={() => onSubmit(rows)}>{button}</button>
    </div>
  );
}

export function MyProfile() {
  const [me, setMe] = useState<Profile | null>(null);
  const [msg, setMsg] = useState("");
  const [off, setOff] = useState({ kind: "time_off", start_date: "", end_date: "", note: "" });
  const load = () => api<Profile>("/api/me/profile").then(setMe);
  useEffect(() => { load(); }, []);
  async function send(body: unknown) {
    try {
      await api("/api/me/requests", "POST", body);
      setMsg("Request sent. You will get an email when it is decided.");
      load();
    } catch (e) { setMsg((e as Error).message); }
  }
  if (!me) return null;
  return (
    <section>
      <h2>My training and requests</h2>
      <p className="ok">{msg}</p>
      <h3>My training status</h3>
      <TrainingList items={me.training} />
      <h3>My weekly availability</h3>
      <p>Changes are sent to the director or office assistant for approval.</p>
      <WeeklyEditor initial={me.availability} button="Request this pattern" onSubmit={(windows) => send({ kind: "weekly", windows })} />
      <h3>Ask for time off or mark a day unavailable</h3>
      <form onSubmit={(e) => { e.preventDefault(); send({ ...off, note: off.note || null }); }} className="stack">
        <select aria-label="Kind of request" value={off.kind} onChange={(e) => setOff({ ...off, kind: e.target.value })}>
          <option value="time_off">Time off</option><option value="unavailable">Unavailable</option>
        </select>
        <label>From <input type="date" value={off.start_date} onChange={(e) => setOff({ ...off, start_date: e.target.value })} required /></label>
        <label>To <input type="date" value={off.end_date} onChange={(e) => setOff({ ...off, end_date: e.target.value })} required /></label>
        <input value={off.note} onChange={(e) => setOff({ ...off, note: e.target.value })} placeholder="Note (optional)" />
        <button>Send request</button>
      </form>
      <h3>My requests</h3>
      <table>
        <tbody>
          {me.requests.map((r) => (
            <tr key={r.id}>
              <td>{r.summary}</td><td><Badge status={r.status} /></td><td>{r.decision_note ?? ""}</td>
              <td>{r.status === "pending" && <button onClick={async () => { await api(`/api/me/requests/${r.id}/cancel`, "POST"); load(); }}>Cancel</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function PendingRequests() {
  const [rows, setRows] = useState<Req[]>([]);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  const load = () => api<Req[]>("/api/requests").then(setRows);
  useEffect(() => { load(); }, []);
  async function decide(id: number, approve: boolean) {
    try {
      await api(`/api/requests/${id}/decide`, "POST", { approve, note: notes[id] || null });
      setMsg(approve ? "Approved" : "Denied");
      load();
    } catch (e) { setMsg((e as Error).message); }
  }
  return (
    <section>
      <h2>Requests to approve</h2>
      <p className="ok">{msg}</p>
      {!rows.length && <p>Nothing waiting.</p>}
      <table>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.name}</td><td>{r.summary}</td><td>{r.note}</td>
              <td><input placeholder="Note to staff (optional)" value={notes[r.id] ?? ""} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} /></td>
              <td><button onClick={() => decide(r.id, true)}>Approve</button> <button onClick={() => decide(r.id, false)}>Deny</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
