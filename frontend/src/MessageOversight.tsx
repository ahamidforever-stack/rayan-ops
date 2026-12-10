import { useEffect, useState } from "react";
import { api } from "./api";

type Row = { child_id: number; child: string; messages: number; last_at: string; last_from_parent: boolean; unread_by_staff: number; waiting_hours: number | null; late: boolean };
type Msg = { id: number; from_parent: boolean; sender: string; body: string; created_at: string };
const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

/** Director and admin only: every family conversation, read-only. Opening one never marks it as read. */
export default function MessageOversight() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [open, setOpen] = useState<Row | null>(null);
  const [thread, setThread] = useState<Msg[]>([]);
  const [error, setError] = useState(""); const [q, setQ] = useState(""); const [onlyLate, setOnlyLate] = useState(false);
  useEffect(() => { api<Row[]>("/api/care/messages/oversight").then(setRows).catch((e) => setError((e as Error).message)); }, []);
  async function show(r: Row) {
    setOpen(r); setError("");
    try { setThread(await api<Msg[]>(`/api/care/messages/oversight/${r.child_id}`)); } catch (e) { setError((e as Error).message); }
  }
  const shown = (rows ?? []).filter((r) => (!onlyLate || r.late) && r.child.toLowerCase().includes(q.toLowerCase()));
  return (
    <section aria-label="Message oversight">
      <h2>Family messages</h2>
      <p>Every conversation between families and teachers. This view is read only, and looking at a conversation here does not mark it as read for the teachers. Each time you open one, it is recorded in the audit trail (who looked, not what was said).</p>
      <p className="error" role="alert">{error}</p>
      <p>
        <label>Find a child <input value={q} onChange={(e) => setQ(e.target.value)} /></label>{" "}
        <label><input type="checkbox" checked={onlyLate} onChange={(e) => setOnlyLate(e.target.checked)} /> Only late replies</label>
      </p>
      {!rows ? <p>Loading...</p> : shown.length === 0 ? <p>No conversations to show.</p> : (
        <table aria-label="Conversations">
          <thead><tr><th>Child</th><th>Messages</th><th>Last message</th><th>Status</th><th></th></tr></thead>
          <tbody>{shown.map((r) => (
            <tr key={r.child_id}>
              <td>{r.child}</td><td>{r.messages}</td><td>{when(r.last_at)}</td>
              <td>{r.late ? <span className="badge bad">Waiting {r.waiting_hours} h</span> : r.waiting_hours !== null ? <span className="badge pending">Waiting {r.waiting_hours} h</span> : <span className="badge ok">Answered</span>}{r.unread_by_staff > 0 && <> <small>{r.unread_by_staff} not yet opened by staff</small></>}</td>
              <td><button onClick={() => show(r)}>Read conversation about {r.child}</button></td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {open && (
        <div className="panel" aria-label={`Conversation about ${open.child}`}>
          <h3>{open.child}</h3>
          <ul>{thread.map((m) => <li key={m.id}><strong>{m.from_parent ? "Family" : m.sender}</strong> <small>{when(m.created_at)}</small><br />{m.body}</li>)}</ul>
          <button onClick={() => setOpen(null)}>Close</button>
        </div>
      )}
    </section>
  );
}
