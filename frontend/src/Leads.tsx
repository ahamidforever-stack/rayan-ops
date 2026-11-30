import { useEffect, useState } from "react";
import { api, LeadDetail, LeadRow } from "./api";

const COLUMNS = [
  "new", "tour_scheduled", "toured", "interested", "pending_paperwork",
  "waiting_for_cca", "active", "waitlist", "not_enrolled",
];
const SOURCES = ["website", "phone", "google_business_profile", "referral", "walk_in", "care_com", "daycare_com", "winnie", "facebook", "other"];
const REASONS = ["price", "hours", "location", "chose_elsewhere", "no_response", "no_longer_needed", "other"];
const label = (s: string) => s.replace(/_/g, " ");

function QuickAdd({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ parent_name: "", email: "", phone: "", child_name: "", source: "phone", language: "en" });
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent, allow = false) {
    e.preventDefault();
    setError("");
    try {
      await api("/api/leads", "POST", { ...f, email: f.email || null, phone: f.phone || null, child_name: f.child_name || null, allow_duplicate: allow });
      setF({ ...f, parent_name: "", email: "", phone: "", child_name: "" });
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form onSubmit={submit} className="quickadd">
      <input value={f.parent_name} onChange={set("parent_name")} placeholder="Parent name" required />
      <input value={f.email} onChange={set("email")} placeholder="Email" type="email" />
      <input value={f.phone} onChange={set("phone")} placeholder="Phone" />
      <input value={f.child_name} onChange={set("child_name")} placeholder="Child name" />
      <select aria-label="Source" value={f.source} onChange={set("source")}>{SOURCES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>
      <select aria-label="Language" value={f.language} onChange={set("language")}>
        <option value="en">English</option><option value="es">Español</option><option value="ar">العربية</option>
      </select>
      <button>Add lead</button>
      {error && (
        <span className="error">
          {error} {error.includes("already exists") && <button type="button" onClick={(e) => submit(e, true)}>Add anyway</button>}
        </span>
      )}
    </form>
  );
}

function Detail({ id, onChange, onClose }: { id: number; onChange: () => void; onClose: () => void }) {
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [note, setNote] = useState("");
  const [tour, setTour] = useState("");
  const [error, setError] = useState("");
  const load = () => api<LeadDetail>(`/api/leads/${id}`).then(setLead);
  useEffect(() => { load(); }, [id]);
  async function act(path: string, body?: unknown, method = "POST") {
    setError("");
    try {
      setLead(await api<LeadDetail>(path, method, body));
      onChange();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  async function status(s: string) {
    let reason: string | undefined;
    if (s === "not_enrolled") {
      reason = window.prompt(`Reason: ${REASONS.join(", ")}`) ?? undefined;
      if (!reason) return;
    }
    act(`/api/leads/${id}/status`, { status: s, reason });
  }
  if (!lead) return null;
  return (
    <aside className="detail">
      <button onClick={onClose}>Close</button>
      <h3>{lead.parent_name} {lead.child_name && <small>({lead.child_name})</small>}</h3>
      <p>{lead.email} {lead.phone} · {label(lead.source)} · {lead.language}</p>
      <label>Status{" "}
        <select aria-label="Change status" value={lead.status} onChange={(e) => status(e.target.value)}>
          {COLUMNS.map((c) => <option key={c} value={c}>{label(c)}</option>)}
        </select>
      </label>
      <label><input type="checkbox" checked={lead.paid} onChange={(e) => act(`/api/leads/${id}`, { paid: e.target.checked }, "PATCH")} /> Paid</label>
      <label><input type="checkbox" checked={lead.cca} onChange={(e) => act(`/api/leads/${id}`, { cca: e.target.checked }, "PATCH")} /> CCA family</label>
      {lead.cca && <label><input type="checkbox" checked={lead.cca_approved} onChange={(e) => act(`/api/leads/${id}`, { cca_approved: e.target.checked }, "PATCH")} /> CCA approved</label>}
      <label><input type="checkbox" checked={lead.replied} onChange={(e) => act(`/api/leads/${id}/replied`, { replied: e.target.checked })} /> Parent replied (pauses automatic emails)</label>
      <p className="error">{error}</p>
      <h4>Paperwork ({lead.paperwork_done}/{lead.paperwork_total})</h4>
      {lead.paperwork.map((p) => (
        <label key={p.item}><input type="checkbox" checked={p.done} onChange={(e) => act(`/api/leads/${id}/paperwork`, { item: p.item, done: e.target.checked })} /> {label(p.item)}</label>
      ))}
      <h4>Tours</h4>
      {lead.tours.map((t) => (
        <div key={t.id}>{new Date(t.scheduled_at).toLocaleString()} · {t.outcome}{" "}
          {t.outcome === "scheduled" && (<>
            <button onClick={() => act(`/api/tours/${t.id}/outcome`, { outcome: "attended" })}>Attended</button>
            <button onClick={() => act(`/api/tours/${t.id}/outcome`, { outcome: "no_show" })}>No-show</button>
          </>)}
        </div>
      ))}
      <input type="datetime-local" aria-label="Tour date and time" value={tour} onChange={(e) => setTour(e.target.value)} />
      <button disabled={!tour} onClick={() => { act(`/api/leads/${id}/tours`, { scheduled_at: new Date(tour).toISOString() }); setTour(""); }}>Book tour</button>
      <h4>Notes</h4>
      <form onSubmit={(e) => { e.preventDefault(); act(`/api/leads/${id}/notes`, { body: note }); setNote(""); }}>
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note" />
        <button disabled={!note}>Save</button>
      </form>
      <ul>{[...lead.notes].reverse().map((n) => <li key={n.id} className={n.kind}>{new Date(n.created_at).toLocaleDateString()} · {n.body}</li>)}</ul>
    </aside>
  );
}

export default function Leads() {
  const [board, setBoard] = useState<Record<string, LeadRow[]>>({});
  const [open, setOpen] = useState<number | null>(null);
  const load = () => api<Record<string, LeadRow[]>>("/api/leads/board").then(setBoard).catch(() => undefined);
  useEffect(() => { load(); }, []);
  return (
    <section>
      <h2>Leads</h2>
      <QuickAdd onDone={load} />
      <div className="board" tabIndex={0} role="region" aria-label="Lead pipeline board">
        {COLUMNS.map((c) => (
          <div key={c} className="col">
            <h4>{label(c)} ({board[c]?.length ?? 0})</h4>
            {(board[c] ?? []).map((l) => (
              <div key={l.id} className="card" onClick={() => setOpen(l.id)}>
                <strong>{l.parent_name}</strong>
                <div>{l.child_name}</div>
                <small>Paperwork {l.paperwork_done}/{l.paperwork_total}{l.replied ? " · replied" : ""}</small>
              </div>
            ))}
          </div>
        ))}
      </div>
      {open !== null && <Detail id={open} onChange={load} onClose={() => setOpen(null)} />}
    </section>
  );
}
