import { useEffect, useState } from "react";
import { api, JOB_TITLES, TItem, User } from "./api";
import { Badge, itemText, label } from "./Common";

type Matrix = { types: { id: number; name: string; kind: string }[]; rows: { user_id: number; name: string; job_title: string; cells: Record<string, TItem | null> }[] };
type TType = {
  id: number; name: string; kind: string; renewal_months: number | null; due_days_after_start: number | null; hours_required: number | null;
  counts_hours: boolean; required_job_titles: string[]; safety_critical: boolean; active: boolean;
};
const SHORT: Record<string, string> = { current: "OK", expiring: "Soon", expired: "Expired", missing: "Missing" };

function Types({ canEdit }: { canEdit: boolean }) {
  const [types, setTypes] = useState<TType[]>([]);
  const [edit, setEdit] = useState<TType | null>(null);
  const [msg, setMsg] = useState("");
  const load = () => api<TType[]>("/api/training/types").then(setTypes);
  useEffect(() => { load(); }, []);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!edit) return;
    const { id, ...body } = edit;
    try {
      if (id) await api(`/api/training/types/${id}`, "PUT", body);
      else await api("/api/training/types", "POST", body);
      setEdit(null); setMsg("Saved"); load();
    } catch (err) { setMsg((err as Error).message); }
  }
  const num = (v: string) => (v === "" ? null : Number(v));
  return (
    <section>
      <h3>Training and record types</h3>
      <p>Who needs what, and how often it renews, is set here. These starting values are not confirmed: the director checks each against Iowa HHS rules.</p>
      <p className="ok">{msg}</p>
      <table>
        <thead><tr><th>Name</th><th>Renews (months)</th><th>Required for</th><th /></tr></thead>
        <tbody>
          {types.map((t) => (
            <tr key={t.id} className={t.active ? "" : "inactive"}>
              <td>{t.name}{t.safety_critical ? " (room safety)" : ""}</td><td>{t.renewal_months ?? (t.due_days_after_start ? `due ${t.due_days_after_start} days after start` : "once")}</td>
              <td>{t.required_job_titles.map(label).join(", ")}</td>
              <td>{canEdit && <button onClick={() => setEdit(t)}>Edit</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {canEdit && !edit && <button onClick={() => setEdit({ id: 0, name: "", kind: "training", renewal_months: null, due_days_after_start: null, hours_required: null, counts_hours: false, required_job_titles: [], safety_critical: false, active: true })}>Add a type</button>}
      {edit && (
        <form onSubmit={save} className="stack">
          <input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} placeholder="Name" required />
          <select aria-label="Kind" value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}><option value="training">Training</option><option value="record">Staff record</option></select>
          <label>Renews every (months, blank = never) <input value={edit.renewal_months ?? ""} onChange={(e) => setEdit({ ...edit, renewal_months: num(e.target.value) })} inputMode="numeric" /></label>
          <label>Due within (days after start, blank = none) <input value={edit.due_days_after_start ?? ""} onChange={(e) => setEdit({ ...edit, due_days_after_start: num(e.target.value) })} inputMode="numeric" /></label>
          <label><input type="checkbox" checked={edit.counts_hours} onChange={(e) => setEdit({ ...edit, counts_hours: e.target.checked })} /> Counts hours over 12 months</label>
          {edit.counts_hours && <label>Hours required per year <input value={edit.hours_required ?? ""} onChange={(e) => setEdit({ ...edit, hours_required: num(e.target.value) })} inputMode="decimal" /></label>}
          <label><input type="checkbox" checked={edit.safety_critical} onChange={(e) => setEdit({ ...edit, safety_critical: e.target.checked })} /> Room safety (CPR or first aid): scheduler warns if nobody current</label>
          <label><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} /> In use</label>
          <fieldset><legend>Required for</legend>
            {JOB_TITLES.map((j) => (
              <label key={j}><input type="checkbox" checked={edit.required_job_titles.includes(j)} onChange={(e) => setEdit({ ...edit, required_job_titles: e.target.checked ? [...edit.required_job_titles, j] : edit.required_job_titles.filter((x) => x !== j) })} /> {label(j)} </label>
            ))}
          </fieldset>
          <div><button>Save</button> <button type="button" onClick={() => setEdit(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

export default function Training({ user }: { user: User }) {
  const [m, setM] = useState<Matrix | null>(null);
  const [msg, setMsg] = useState("");
  const canEdit = user.role === "admin" || user.role === "director";
  useEffect(() => { api<Matrix>("/api/training/matrix").then(setM); }, []);
  async function runAlerts() {
    try { const r = await api<{ queued: number; blocked: number }>("/api/training/alerts/run", "POST"); setMsg(`${r.queued} alert emails queued, ${r.blocked} blocked (template not approved or missing wording)`); }
    catch (e) { setMsg((e as Error).message); }
  }
  if (!m) return null;
  return (
    <section>
      <h2>Compliance matrix</h2>
      <p>
        <a href="/api/training/export.csv">Download for a licensing visit (CSV)</a>{" "}
        {canEdit && <button onClick={runAlerts}>Check alerts now</button>} <span className="ok">{msg}</span>
      </p>
      <div className="matrix" tabIndex={0} role="region" aria-label="Compliance matrix">
        <table>
          <thead><tr><th>Staff</th>{m.types.map((t) => <th key={t.id} className="rot">{t.name}</th>)}</tr></thead>
          <tbody>
            {m.rows.map((r) => (
              <tr key={r.user_id}>
                <td>{r.name}<br /><small>{label(r.job_title)}</small></td>
                {m.types.map((t) => {
                  const c = r.cells[String(t.id)];
                  return c ? <td key={t.id} className={`cell ${c.status}`} title={`${t.name}: ${itemText(c)}`}>{SHORT[c.status]}</td> : <td key={t.id} className="cell na">-</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p><Badge status="current" text="OK" /> <Badge status="expiring" text="Soon" /> <Badge status="expired" text="Expired" /> <Badge status="missing" text="Missing" /> A dash means not required for that job.</p>
      <Types canEdit={canEdit} />
    </section>
  );
}
