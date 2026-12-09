import { useEffect, useState } from "react";
import { api, User } from "./api";

type Check = { id: number; name: string; frequency: string; items: string[]; active: boolean; last_run_on: string | null; due: boolean };
type Action = { id: number; item: string; description: string | null; assigned_to: string | null; due_date: string | null; overdue: boolean };
type Status = { today: string; checklists: Check[]; open_actions: Action[] };
type Res = { ok: boolean; note: string };

export default function Safety({ user }: { user: User }) {
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const [st, setSt] = useState<Status | null>(null);
  const [run, setRun] = useState<Check | null>(null);
  const [res, setRes] = useState<Res[]>([]);
  const [edit, setEdit] = useState<{ id: number | null; name: string; frequency: string; items: string; active: boolean } | null>(null);
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const load = () => api<Status>("/api/safety/status").then(setSt).catch((e) => setError((e as Error).message));
  useEffect(() => { load(); }, []);
  const start = (c: Check) => { setRun(c); setRes(c.items.map(() => ({ ok: true, note: "" }))); setNote(""); setError(""); };
  async function submit() {
    if (!run) return;
    setError("");
    try {
      const r = await api<{ failed: number }>(`/api/safety/checklists/${run.id}/run`, "POST", { results: res.map((x) => ({ ok: x.ok, note: x.note || null })) });
      setNote(r.failed ? `Saved. ${r.failed} problem(s) added to the fix list.` : "Saved. All clear."); setRun(null); load();
    } catch (e) { setError((e as Error).message); }
  }
  async function done(a: Action) {
    try { await api(`/api/safety/actions/${a.id}/done`, "POST", {}); load(); } catch (e) { setError((e as Error).message); }
  }
  async function saveList() {
    if (!edit) return;
    setError("");
    const body = { name: edit.name, frequency: edit.frequency, items: edit.items.split("\n"), active: edit.active };
    try { await (edit.id ? api(`/api/safety/checklists/${edit.id}`, "PUT", body) : api("/api/safety/checklists", "POST", body)); setEdit(null); load(); }
    catch (e) { setError((e as Error).message); }
  }
  return (
    <>
      <h1>Safety checks</h1>
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      {st && (
        <table aria-label="Checklists">
          <thead><tr><th>Checklist</th><th>How often</th><th>Last done</th><th>Status</th><th><span className="sr-only">Do</span></th></tr></thead>
          <tbody>{st.checklists.map((c) => (
            <tr key={c.id} className={c.due ? "overdue" : ""}>
              <td>{c.name}{!c.active && " (off)"}</td><td>{c.frequency}</td><td>{c.last_run_on ?? "never"}</td><td>{!c.active ? "Off" : c.due ? "Due" : "Done for now"}</td>
              <td>{c.active && <button onClick={() => start(c)} aria-label={`Do now: ${c.name}`}>Do now</button>}{manager && <> <button onClick={() => setEdit({ id: c.id, name: c.name, frequency: c.frequency, items: c.items.join("\n"), active: c.active })} aria-label={`Edit ${c.name}`}>Edit</button></>}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {manager && !edit && <p><button onClick={() => setEdit({ id: null, name: "", frequency: "weekly", items: "", active: true })}>New checklist</button></p>}
      {edit && (
        <div className="panel" role="group" aria-label="Edit checklist">
          <label>Name <input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>{" "}
          <label>How often <select value={edit.frequency} onChange={(e) => setEdit({ ...edit, frequency: e.target.value })}>{["daily", "weekly", "monthly", "quarterly"].map((f) => <option key={f}>{f}</option>)}</select></label>{" "}
          <label><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} /> In use</label>
          <div><label>Items, one per line<br /><textarea rows={6} style={{ width: "100%" }} value={edit.items} onChange={(e) => setEdit({ ...edit, items: e.target.value })} /></label></div>
          <button onClick={saveList}>Save checklist</button> <button onClick={() => setEdit(null)}>Cancel</button>
        </div>
      )}
      {run && (
        <section className="panel" aria-label={run.name}>
          <h2>{run.name}</h2>
          {run.items.map((item, i) => (
            <fieldset key={i}><legend>{item}</legend>
              <label><input type="radio" name={`r${i}`} checked={res[i]?.ok} onChange={() => setRes(res.map((x, j) => (j === i ? { ...x, ok: true } : x)))} /> OK</label>{" "}
              <label><input type="radio" name={`r${i}`} checked={!res[i]?.ok} onChange={() => setRes(res.map((x, j) => (j === i ? { ...x, ok: false } : x)))} /> Problem</label>
              {!res[i]?.ok && <div><label>What is wrong <input style={{ width: "100%" }} value={res[i]?.note ?? ""} onChange={(e) => setRes(res.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))} /></label></div>}
            </fieldset>
          ))}
          <button onClick={submit}>Save results</button> <button onClick={() => setRun(null)}>Cancel</button>
        </section>
      )}
      <h2>Things to fix</h2>
      {st && st.open_actions.length === 0 && <p>Nothing to fix right now.</p>}
      {st && st.open_actions.length > 0 && (
        <table aria-label="Things to fix">
          <thead><tr><th>Problem</th><th>Who</th><th>Due</th><th><span className="sr-only">Done</span></th></tr></thead>
          <tbody>{st.open_actions.map((a) => (
            <tr key={a.id} className={a.overdue ? "overdue" : ""}><td>{a.item}<br /><small>{a.description}</small></td><td>{a.assigned_to ?? "Not assigned"}</td><td>{a.due_date}{a.overdue && " (late)"}</td><td><button onClick={() => done(a)} aria-label={`Mark fixed: ${a.item}`}>Mark fixed</button></td></tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}
