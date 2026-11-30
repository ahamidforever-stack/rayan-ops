import { useEffect, useState } from "react";
import { api, User } from "./api";

type Row = { id: number; subject: string; intended_recipient: string; send_after: string };
type Detail = { id: number; subject: string; body: string; intended_recipient: string; to: string[]; test_mode: boolean };

export function Review({ user }: { user: User }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [open, setOpen] = useState<Detail | null>(null);
  const [msg, setMsg] = useState("");
  const load = () => api<Row[]>("/api/messages?status=needs_review").then(setRows);
  useEffect(() => { load(); }, []);
  const decide = async (id: number, action: "release" | "discard") => {
    try { await api(`/api/messages/${id}/${action}`, "POST"); setMsg(action === "release" ? "Released. It will go out at the next allowed time." : "Discarded."); setOpen(null); load(); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <section>
      <h2>Emails waiting for review</h2>
      <p>Offers of a spot and any email that quotes rates wait here until the director reads and releases them.</p>
      <p className="ok">{msg}</p>
      {rows.length === 0 ? <p>Nothing is waiting.</p> : (
        <table>
          <thead><tr><th>To</th><th>Subject</th><th /></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.id}><td>{r.intended_recipient}</td><td>{r.subject}</td><td><button onClick={async () => setOpen(await api<Detail>(`/api/messages/${r.id}`))}>Read</button></td></tr>)}</tbody>
        </table>
      )}
      {open && (
        <div className="panel">
          <h3>{open.subject}</h3>
          <p>To: {open.intended_recipient}{open.test_mode && " (test mode: it will go to the test address instead)"}</p>
          <pre style={{ whiteSpace: "pre-wrap" }}>{open.body}</pre>
          {user.role === "director" ? <p><button onClick={() => decide(open.id, "release")}>Release</button> <button onClick={() => decide(open.id, "discard")}>Discard</button></p> : <p>Only the director can release or discard.</p>}
        </div>
      )}
    </section>
  );
}

export function CalendarLink() {
  const [url, setUrl] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => { api<{ url: string | null }>("/api/me/calendar-link").then((r) => setUrl(r.url)); }, []);
  const set = async (method: "POST" | "DELETE") => {
    const r = await api<{ url: string | null }>("/api/me/calendar-link", method);
    setUrl(r.url);
    setMsg(method === "POST" ? "Link ready. Anyone with it can see the calendar, so keep it private." : "Calendar link turned off.");
  };
  return (
    <section>
      <h2>My calendar link</h2>
      <p>Shows tours, tasks due, training that expires, rate sheet end dates and your shifts. It is read-only. In Google Calendar choose Other calendars, From URL, and paste the link.</p>
      {url ? <p><code>{url}</code></p> : <p>No link yet.</p>}
      <button onClick={() => set("POST")}>{url ? "Make a new link (the old one stops working)" : "Create my link"}</button>{" "}
      {url && <button onClick={() => set("DELETE")}>Turn off</button>}
      <p className="ok">{msg}</p>
    </section>
  );
}
