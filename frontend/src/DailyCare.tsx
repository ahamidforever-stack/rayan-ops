import { useEffect, useState } from "react";
import { api, User } from "./api";

type Kid = { child_id: number; name: string; room_id: number | null; entries: number; published: boolean; summary: string | null };
type Entry = { id: number; at: string; kind: string; detail: string | null; minutes: number | null };
type Day = { child: string; day: string; entries: Entry[]; summary: string | null; published: boolean };
type Msg = { id: number; from_parent: boolean; sender: string; body: string; created_at: string };
type Inbox = { child_id: number; child: string; unread: number };

const KINDS: [string, string][] = [["nap", "Nap"], ["diaper", "Diaper"], ["potty", "Potty"], ["bottle", "Bottle"], ["meal", "Meal eaten"], ["activity", "Activity"], ["mood", "Mood"], ["note", "Note"]];
const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

function Messages({ childId, name, onRead }: { childId: number; name: string; onRead: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [body, setBody] = useState(""); const [error, setError] = useState("");
  const load = () => api<Msg[]>(`/api/care/messages/${childId}`).then((m) => { setMsgs(m); onRead(); }).catch((e) => setError((e as Error).message));
  useEffect(() => { load(); }, [childId]);
  async function send() {
    setError("");
    try { await api(`/api/care/messages/${childId}`, "POST", { body }); setBody(""); load(); } catch (e) { setError((e as Error).message); }
  }
  return (
    <section aria-label={`Messages about ${name}`}>
      <h3>Messages with {name}'s family</h3>
      {msgs.length === 0 && <p>No messages yet.</p>}
      <ul>{msgs.map((m) => <li key={m.id}><strong>{m.from_parent ? "Parent" : m.sender}</strong> <small>{time(m.created_at)}</small><br />{m.body}</li>)}</ul>
      <textarea aria-label="Write a message" rows={3} style={{ width: "100%" }} value={body} onChange={(e) => setBody(e.target.value)} />
      <button onClick={send} disabled={!body.trim()}>Send message</button>
      <p className="error" role="alert">{error}</p>
    </section>
  );
}

export default function DailyCare({ user }: { user: User }) {
  const [kids, setKids] = useState<Kid[]>([]);
  const [inbox, setInbox] = useState<Inbox[]>([]);
  const [sel, setSel] = useState<Kid | null>(null);
  const [day, setDay] = useState<Day | null>(null);
  const [kind, setKind] = useState("nap"); const [detail, setDetail] = useState(""); const [minutes, setMinutes] = useState("");
  const [summary, setSummary] = useState("");
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const loadList = () => {
    api<{ children: Kid[] }>("/api/care/day").then((d) => setKids(d.children)).catch((e) => setError((e as Error).message));
    api<Inbox[]>("/api/care/messages/inbox").then(setInbox).catch(() => undefined);
  };
  const loadDay = (id: number) => api<Day>(`/api/care/children/${id}`).then((d) => { setDay(d); setSummary(d.summary ?? ""); });
  useEffect(loadList, []);
  const open = (k: Kid) => { setSel(k); setNote(""); setError(""); loadDay(k.child_id); };
  async function add() {
    if (!sel) return;
    setError(""); setNote("");
    try {
      await api(`/api/care/children/${sel.child_id}/entries`, "POST", { kind, detail: detail || null, minutes: kind === "nap" ? Number(minutes) || null : null });
      setDetail(""); setMinutes(""); loadDay(sel.child_id); loadList();
    } catch (e) { setError((e as Error).message); }
  }
  async function voidEntry(id: number) {
    try { await api(`/api/care/entries/${id}/void`, "POST"); if (sel) { loadDay(sel.child_id); loadList(); } } catch (e) { setError((e as Error).message); }
  }
  async function publish() {
    if (!sel) return;
    setError("");
    try { await api(`/api/care/children/${sel.child_id}/publish`, "POST", { summary: summary || null }); setNote(`Sent to ${sel.name}'s family.`); loadDay(sel.child_id); loadList(); }
    catch (e) { setError((e as Error).message); }
  }
  return (
    <>
      <h1>Daily care</h1>
      <p>Children who are checked in today. Add what happened, then send the day to the family.</p>
      {inbox.length > 0 && <p role="status"><strong>Unread parent messages:</strong> {inbox.map((i) => <button key={i.child_id} onClick={() => { const k = kids.find((x) => x.child_id === i.child_id); if (k) open(k); }}>{i.child} ({i.unread})</button>)}</p>}
      {kids.length === 0 && <p>No one is checked in yet. Use the Check-in tab first.</p>}
      <table aria-label="Children here today">
        <thead><tr><th>Child</th><th className="num">Entries</th><th>Sent to family</th><th><span className="sr-only">Open</span></th></tr></thead>
        <tbody>{kids.map((k) => (
          <tr key={k.child_id}><td>{k.name}</td><td className="num">{k.entries}</td><td>{k.published ? "Sent" : "Not yet"}</td><td><button onClick={() => open(k)}>Open {k.name}</button></td></tr>
        ))}</tbody>
      </table>
      {sel && day && (
        <section aria-label={`Day for ${sel.name}`}>
          <h2>{sel.name}: today</h2>
          {day.entries.length === 0 ? <p>Nothing recorded yet.</p> : (
            <ul>{day.entries.map((e) => (
              <li key={e.id}>{time(e.at)} · <strong>{KINDS.find((k) => k[0] === e.kind)?.[1] ?? e.kind}</strong>{e.minutes ? ` ${e.minutes} min` : ""}{e.detail ? `: ${e.detail}` : ""} {!day.published && <button onClick={() => voidEntry(e.id)} aria-label={`Remove ${e.kind} entry`}>Remove</button>}</li>
            ))}</ul>
          )}
          {!day.published && (
            <div className="panel">
              <label>What happened <select value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>{" "}
              {kind === "nap" && <label>Minutes <input type="number" min={1} max={360} value={minutes} onChange={(e) => setMinutes(e.target.value)} style={{ width: 70 }} /></label>}{" "}
              <label>Details <input value={detail} onChange={(e) => setDetail(e.target.value)} placeholder="optional for diaper, nap" /></label>{" "}
              <button onClick={add}>Add entry</button>
              <div><label>Short message to the family<br /><textarea rows={2} style={{ width: "100%" }} value={summary} onChange={(e) => setSummary(e.target.value)} /></label></div>
              <button onClick={publish}>Send day to family</button>
            </div>
          )}
          {day.published && <p role="status">This day was sent to the family.{day.summary ? ` Message: ${day.summary}` : ""}</p>}
          <p className="ok" role="status">{note}</p>
          <Messages childId={sel.child_id} name={sel.name} onRead={loadList} />
        </section>
      )}
      <p className="error" role="alert">{error}</p>
      <small>Signed in as {user.name}. Do not write other children's names in a family's notes.</small>
    </>
  );
}
