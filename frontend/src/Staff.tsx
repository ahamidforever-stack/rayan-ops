import { useEffect, useState } from "react";
import { api, JOB_TITLES, Profile, User } from "./api";
import { Badge, label, TrainingList } from "./Common";
import { WeeklyEditor } from "./Requests";

type Row = {
  user_id: number; name: string; email: string; job_title: string; employment_type: string; start_date: string | null;
  phone: string | null; hourly_rate: number | null; active: boolean; max_weekly_hours: number | null; notes: string | null;
  training: Record<string, number>;
};
type TType = { id: number; name: string; kind: string; counts_hours: boolean };
type Rec = { id: number; type_id: number; completed_on: string; provider: string | null; expires_on: string | null; hours: number | null; has_certificate: boolean; certificate_name: string | null };

function AddStaff({ onDone }: { onDone: () => void }) {
  const blank = { name: "", email: "", job_title: "assistant_teacher", employment_type: "full_time", start_date: "", phone: "", hourly_rate: "" };
  const [f, setF] = useState(blank);
  const [msg, setMsg] = useState("");
  const [temp, setTemp] = useState("");
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setMsg(""); setTemp("");
    try {
      const r = await api<{ temporary_password: string; name: string }>("/api/staff", "POST", {
        ...f, start_date: f.start_date || null, phone: f.phone || null, hourly_rate: f.hourly_rate ? Number(f.hourly_rate) : null,
      });
      setTemp(`${r.name} can sign in with the temporary password ${r.temporary_password}. It is shown once; they must choose a new one at first sign-in.`);
      setF(blank);
      onDone();
    } catch (err) { setMsg((err as Error).message); }
  }
  return (
    <form onSubmit={submit} className="quickadd">
      <input value={f.name} onChange={set("name")} placeholder="Full name" required />
      <input value={f.email} onChange={set("email")} placeholder="Email" type="email" required />
      <select aria-label="Job title" value={f.job_title} onChange={set("job_title")}>{JOB_TITLES.map((j) => <option key={j} value={j}>{label(j)}</option>)}</select>
      <select aria-label="Employment type" value={f.employment_type} onChange={set("employment_type")}>
        <option value="full_time">Full time</option><option value="part_time">Part time</option><option value="substitute">Substitute</option>
      </select>
      <label>Start <input type="date" value={f.start_date} onChange={set("start_date")} /></label>
      <input value={f.phone} onChange={set("phone")} placeholder="Phone" />
      <input value={f.hourly_rate} onChange={set("hourly_rate")} placeholder="Hourly pay" inputMode="decimal" />
      <button>Add staff member</button>
      {temp && <p className="ok">{temp}</p>}
      {msg && <span className="error">{msg}</span>}
    </form>
  );
}

function Detail({ id, canEdit, onChange, onClose }: { id: number; canEdit: boolean; onChange: () => void; onClose: () => void }) {
  const [p, setP] = useState<(Profile & Row) | null>(null);
  const [types, setTypes] = useState<TType[]>([]);
  const [recs, setRecs] = useState<Rec[]>([]);
  const [rec, setRec] = useState({ type_id: "", completed_on: "", provider: "", expires_on: "", hours: "" });
  const [msg, setMsg] = useState("");
  const load = () => {
    api<Profile & Row>(`/api/staff/${id}`).then(setP);
    api<Rec[]>(`/api/staff/${id}/training/records`).then(setRecs);
  };
  useEffect(() => { load(); api<TType[]>("/api/training/types").then(setTypes); }, [id]);
  if (!p) return null;
  const sel = types.find((t) => String(t.id) === rec.type_id);
  async function patch(body: unknown) {
    try { await api(`/api/staff/${id}`, "PATCH", body); setMsg("Saved"); load(); onChange(); } catch (e) { setMsg((e as Error).message); }
  }
  async function addRecord(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/api/training/records", "POST", {
        user_id: id, type_id: Number(rec.type_id), completed_on: rec.completed_on, provider: rec.provider || null,
        expires_on: rec.expires_on || null, hours: rec.hours ? Number(rec.hours) : null,
      });
      setRec({ type_id: "", completed_on: "", provider: "", expires_on: "", hours: "" });
      setMsg("Record added"); load(); onChange();
    } catch (err) { setMsg((err as Error).message); }
  }
  async function upload(recordId: number, file: File) {
    const fd = new FormData();
    fd.append("file", file);
    const csrf = document.cookie.split("; ").find((c) => c.startsWith("csrf_token="))?.split("=")[1] ?? "";
    const res = await fetch(`/api/training/records/${recordId}/certificate`, { method: "POST", body: fd, headers: { "X-CSRF-Token": csrf }, credentials: "same-origin" });
    if (!res.ok) setMsg((await res.json().catch(() => ({ detail: res.statusText }))).detail);
    else { setMsg("Certificate saved"); load(); }
  }
  const typeName = (tid: number) => types.find((t) => t.id === tid)?.name ?? "";
  return (
    <aside className="detail">
      <button onClick={onClose}>Close</button>
      <h3>{p.name} <Badge status={p.active ? "current" : "expired"} text={p.active ? "active" : "inactive"} /></h3>
      <p>{label(p.job_title ?? "")} · {label(p.employment_type)} · {p.email} {p.phone}</p>
      <p>Start {p.start_date ?? "not set"} · Pay {p.hourly_rate !== null ? `$${p.hourly_rate.toFixed(2)}/hr` : "not set"}</p>
      <p className="ok">{msg}</p>
      {canEdit && (
        <p>
          <button onClick={() => { const v = window.prompt("New hourly pay (dollars)", String(p.hourly_rate ?? "")); if (v) patch({ hourly_rate: Number(v) }); }}>Change pay</button>{" "}
          <button onClick={() => { const v = window.prompt("Start date (YYYY-MM-DD)", p.start_date ?? ""); if (v) patch({ start_date: v }); }}>Change start date</button>{" "}
          <button onClick={() => patch({ active: !p.active })}>{p.active ? "Deactivate" : "Reactivate"}</button>
        </p>
      )}
      <h4>Training and records</h4>
      <TrainingList items={p.training} />
      <h4>Add a record</h4>
      <form onSubmit={addRecord} className="stack">
        <select aria-label="Record type" value={rec.type_id} onChange={(e) => setRec({ ...rec, type_id: e.target.value })} required>
          <option value="">Choose training or record</option>
          {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        <label>Completed <input type="date" value={rec.completed_on} onChange={(e) => setRec({ ...rec, completed_on: e.target.value })} required /></label>
        <label>Expires (leave blank to calculate) <input type="date" value={rec.expires_on} onChange={(e) => setRec({ ...rec, expires_on: e.target.value })} /></label>
        <input value={rec.provider} onChange={(e) => setRec({ ...rec, provider: e.target.value })} placeholder="Provider" />
        {sel?.counts_hours && <input value={rec.hours} onChange={(e) => setRec({ ...rec, hours: e.target.value })} placeholder="Hours completed" inputMode="decimal" required />}
        <button>Add record</button>
      </form>
      <h4>History</h4>
      <ul>
        {recs.map((r) => (
          <li key={r.id}>
            {typeName(r.type_id)} · {r.completed_on}{r.expires_on ? ` → ${r.expires_on}` : ""}{r.hours ? ` · ${r.hours} h` : ""}{" "}
            {r.has_certificate ? <a href={`/api/training/records/${r.id}/certificate`}>{r.certificate_name}</a> : <label>certificate: <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => e.target.files?.[0] && upload(r.id, e.target.files[0])} /></label>}
          </li>
        ))}
      </ul>
      <h4>Weekly availability</h4>
      <WeeklyEditor initial={p.availability} button="Save pattern" onSubmit={async (windows) => { try { await api(`/api/staff/${id}/availability`, "PUT", { windows }); setMsg("Availability saved"); load(); } catch (e) { setMsg((e as Error).message); } }} />
      <h4>Time off and exceptions</h4>
      <ul>{p.exceptions.map((x) => <li key={x.id}>{label(x.kind)} {x.start_date}{x.end_date !== x.start_date ? ` to ${x.end_date}` : ""}</li>)}</ul>
    </aside>
  );
}

export default function Staff({ user }: { user: User }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const canEdit = user.role === "admin" || user.role === "director";
  const load = () => api<Row[]>("/api/staff").then(setRows);
  useEffect(() => { load(); }, []);
  return (
    <section>
      <h2>Staff</h2>
      {canEdit && <AddStaff onDone={load} />}
      <table>
        <thead><tr><th>Name</th><th>Job</th><th>Type</th><th>Start</th><th>Pay (restricted)</th><th>Training</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.user_id} className={r.active ? "clickable" : "clickable inactive"} onClick={() => setOpen(r.user_id)}>
              <td>{r.name}</td><td>{label(r.job_title)}</td><td>{label(r.employment_type)}</td><td>{r.start_date}</td>
              <td>{r.hourly_rate !== null ? `$${r.hourly_rate.toFixed(2)}` : ""}</td>
              <td>{(["expired", "missing", "expiring", "current"] as const).map((s) => r.training[s] ? <Badge key={s} status={s} text={`${r.training[s]} ${s}`} /> : null)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {open !== null && <Detail id={open} canEdit={canEdit} onChange={load} onClose={() => setOpen(null)} />}
    </section>
  );
}
