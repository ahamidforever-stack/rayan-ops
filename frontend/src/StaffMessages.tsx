import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export type Waiting = { child_id: number; child: string; unread: number; waiting_hours: number | null; late: boolean; last_at: string };
type Msg = { id: number; from_parent: boolean; sender: string; body: string; created_at: string };
type Kid = { child_id: number; name: string };
const when = (iso: string) => new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const wait = (h: number | null) => (h === null ? "" : h < 1 ? "just now" : h < 24 ? `${Math.round(h)} h` : `${Math.round(h / 24)} d`);

function Thread({ childId, name, onBack }: { childId: number; name: string; onBack: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<Msg[]>(`/api/care/messages/${childId}`).then(setMsgs).catch((e) => setError((e as Error).message)), [childId]);
  useEffect(() => { load(); }, [load]);
  async function send() {
    if (busy) return;
    setBusy(true); setError("");
    try { await api(`/api/care/messages/${childId}`, "POST", { body }); setBody(""); await load(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <section aria-label={`Messages with ${name}'s family`}>
      <p><button className="secondary" onClick={onBack}>Back to messages</button></p>
      <h2>{name}'s family</h2>
      {msgs.length === 0 && <p>No messages yet.</p>}
      <ul className="thread">
        {msgs.map((m) => (
          <li key={m.id} className={m.from_parent ? "from-parent" : "from-staff"}>
            <small><strong>{m.from_parent ? "Family" : m.sender}</strong> · {when(m.created_at)}</small>
            <p>{m.body}</p>
          </li>
        ))}
      </ul>
      <label>Your reply<br /><textarea rows={4} maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} /></label>
      <button disabled={busy || !body.trim()} onClick={send}>Send message</button>
      <p className="error" role="alert">{error}</p>
      <p><small>Write only about this child. Do not use other children's names. For anything urgent or medical, call the family.</small></p>
    </section>
  );
}

export default function StaffMessages({ onChanged }: { onChanged: () => void }) {
  const [rows, setRows] = useState<Waiting[]>([]);
  const [kids, setKids] = useState<Kid[]>([]);
  const [open, setOpen] = useState<{ id: number; name: string } | null>(null);
  const [pick, setPick] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<Waiting[]>("/api/care/messages/waiting").then(setRows).catch((e) => setError((e as Error).message));
    onChanged();
  }, [onChanged]);
  useEffect(() => { load(); api<{ children: Kid[] }>("/api/attendance/board").then((b) => setKids(b.children)).catch(() => undefined); }, [load]);
  if (open) return <Thread childId={open.id} name={open.name} onBack={() => { setOpen(null); load(); }} />;
  return (
    <section>
      <h2>Messages</h2>
      <p className="error" role="alert">{error}</p>
      {rows.length === 0 ? <p role="status">No family is waiting for a reply.</p> : (
        <ul className="kids">
          {rows.map((r) => (
            <li key={r.child_id} className={`kid ${r.late ? "late" : ""}`}>
              <div className="kidhead">
                <strong>{r.child}</strong>
                {r.unread > 0 && <span className="badge">New</span>}
                {r.late && <span className="badge bad">Late</span>}
              </div>
              <small>Waiting {wait(r.waiting_hours)}</small>
              <div className="kidact"><button onClick={() => setOpen({ id: r.child_id, name: r.child })}>Reply to {r.child}'s family</button></div>
            </li>
          ))}
        </ul>
      )}
      <div className="panel">
        <label>Write to a family<br />
          <select value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose a child</option>
            {kids.map((k) => <option key={k.child_id} value={k.child_id}>{k.name}</option>)}
          </select>
        </label>{" "}
        <button disabled={!pick} onClick={() => { const k = kids.find((x) => String(x.child_id) === pick); if (k) setOpen({ id: k.child_id, name: k.name }); }}>Open messages</button>
      </div>
      <p><button className="secondary" onClick={load}>Refresh</button></p>
    </section>
  );
}
