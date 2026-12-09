import { useEffect, useState } from "react";
import { api, User } from "./api";

type Signer = { id: number; name: string; is_center: boolean; status: string; signed_at: string | null; typed_name: string | null; ip_address?: string | null; decline_reason?: string | null };
type Contract = { id: number; child_id: number; child: string; title: string; status: string; start_date: string | null; sent_at: string | null; expires_at: string | null; executed_at: string | null; void_reason: string | null; signers: Signer[]; body?: string };
type Tpl = { id: number; name: string; language: string; body: string; active: boolean; approved: boolean; fields: string[] };
type Attention = { children_without_agreement: { child_id: number; name: string }[]; waiting_for_countersign: Contract[]; waiting_for_family: Contract[]; expired: Contract[] };
type Guardian = { id: number; name: string; has_portal: boolean; children: { child_id: number }[] };
type Kid = { id: number; name: string };

const SAY: Record<string, string> = { draft: "Draft", sent: "Waiting for family", signed: "Needs the center's signature", executed: "Complete", declined: "Declined", void: "Cancelled", expired: "Expired" };
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" }) : "");

export default function Contracts({ user }: { user: User }) {
  const canSign = ["admin", "director"].includes(user.role);
  const [list, setList] = useState<Contract[]>([]);
  const [att, setAtt] = useState<Attention | null>(null);
  const [tpls, setTpls] = useState<Tpl[]>([]);
  const [kids, setKids] = useState<Kid[]>([]);
  const [guardians, setGuardians] = useState<Guardian[]>([]);
  const [form, setForm] = useState({ child_id: "", template_id: "", start_date: "", guardian_ids: [] as number[] });
  const [open, setOpen] = useState<Contract | null>(null);
  const [edit, setEdit] = useState<Tpl | null>(null);
  const [sign, setSign] = useState<{ id: number; name: string; password: string } | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const load = () => {
    api<Contract[]>("/api/contracts").then(setList).catch((e) => setError((e as Error).message));
    api<Attention>("/api/contracts/attention").then(setAtt).catch(() => undefined);
    api<Tpl[]>("/api/contracts/templates").then(setTpls).catch(() => undefined);
  };
  useEffect(() => {
    load();
    api<Kid[]>("/api/children").then(setKids).catch(() => undefined);
    api<Guardian[]>("/api/families/guardians").then(setGuardians).catch(() => undefined);
  }, []);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setError(""); setNote("");
    try { await fn(); setNote(ok); load(); } catch (e) { setError((e as Error).message); }
  };
  const forChild = guardians.filter((g) => g.children.some((c) => c.child_id === Number(form.child_id)));
  async function create() {
    setError(""); setNote("");
    try {
      const c = await api<Contract>("/api/contracts", "POST", { child_id: Number(form.child_id), template_id: Number(form.template_id), start_date: form.start_date || null, guardian_ids: form.guardian_ids });
      setOpen(c); setShowNew(false); setNote("Draft made. Read it, then send it."); load();
    } catch (e) { setError((e as Error).message); }
  }
  async function view(id: number) { setOpen(await api<Contract>(`/api/contracts/${id}`)); }
  return (
    <>
      <h1>Enrollment agreements</h1>
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      {att && (
        <section aria-label="Needs attention">
          <h2>Needs attention</h2>
          {att.waiting_for_countersign.length > 0 && (
            <p><strong>Family has signed, the center must sign:</strong>{" "}
              {att.waiting_for_countersign.map((c) => <button key={c.id} onClick={() => view(c.id)}>{c.child}</button>)}</p>
          )}
          {att.expired.length > 0 && <p><strong>Expired:</strong> {att.expired.map((c) => <button key={c.id} onClick={() => view(c.id)}>{c.child}</button>)}</p>}
          <p><strong>Children with no agreement:</strong> {att.children_without_agreement.length === 0 ? "none" : att.children_without_agreement.map((c) => c.name).join(", ")}</p>
        </section>
      )}
      <p><button onClick={() => setShowNew(!showNew)}>{showNew ? "Cancel" : "New agreement"}</button></p>
      {showNew && (
        <div className="panel" role="group" aria-label="New agreement">
          <label>Child <select value={form.child_id} onChange={(e) => setForm({ ...form, child_id: e.target.value, guardian_ids: [] })}><option value="">Choose a child</option>{kids.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}</select></label>{" "}
          <label>Wording <select value={form.template_id} onChange={(e) => setForm({ ...form, template_id: e.target.value })}><option value="">Choose</option>{tpls.filter((t) => t.active && t.approved).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>{" "}
          <label>Start date <input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></label>
          <fieldset><legend>Who must sign</legend>
            {form.child_id === "" && <small>Choose a child first.</small>}
            {forChild.map((g) => (
              <label key={g.id} style={{ marginRight: 12 }}>
                <input type="checkbox" disabled={!g.has_portal} checked={form.guardian_ids.includes(g.id)} onChange={(e) => setForm({ ...form, guardian_ids: e.target.checked ? [...form.guardian_ids, g.id] : form.guardian_ids.filter((x) => x !== g.id) })} /> {g.name}{!g.has_portal && " (needs a portal login first)"}
              </label>
            ))}
          </fieldset>
          <button onClick={create} disabled={!form.child_id || !form.template_id || form.guardian_ids.length === 0}>Make draft</button>
        </div>
      )}
      {open && (
        <section className="panel" aria-label={`Agreement for ${open.child}`}>
          <h2>{open.title}: {open.child}</h2>
          <p><strong>{SAY[open.status] ?? open.status}</strong>{open.expires_at && open.status === "sent" ? ` · expires ${day(open.expires_at)}` : ""}{open.void_reason ? ` · ${open.void_reason}` : ""}</p>
          <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit" }}>{open.body}</pre>
          <ul>{open.signers.map((s) => <li key={s.id}>{s.name}: {s.status}{s.signed_at ? ` on ${day(s.signed_at)}` : ""}{s.typed_name ? `, signed as "${s.typed_name}"` : ""}{s.decline_reason ? `, reason: ${s.decline_reason}` : ""}</li>)}</ul>
          {open.status === "draft" && <button onClick={() => act(() => api(`/api/contracts/${open.id}/send`, "POST"), "Sent to the family.")}>Send to family</button>}{" "}
          {open.status === "sent" && <button onClick={() => act(() => api(`/api/contracts/${open.id}/remind`, "POST"), "Reminder sent; the deadline restarts.")}>Send reminder</button>}{" "}
          {open.status === "signed" && canSign && <button onClick={() => setSign({ id: open.id, name: "", password: "" })}>Sign for the center</button>}{" "}
          {["sent", "signed", "executed", "declined", "draft"].includes(open.status) && (
            <button onClick={() => { const reason = window.prompt("Why is this being cancelled?"); if (reason) act(() => api(`/api/contracts/${open.id}/void`, "POST", { reason }), "Cancelled."); }}>Cancel agreement</button>
          )}{" "}
          {["sent", "signed", "executed"].includes(open.status) && <a href={`/api/contracts/${open.id}/pdf`}>Download PDF</a>}{" "}
          <button onClick={() => setOpen(null)}>Close</button>
        </section>
      )}
      {sign && (
        <div className="panel" role="group" aria-label="Sign for the center">
          <label>Type your full name <input value={sign.name} onChange={(e) => setSign({ ...sign, name: e.target.value })} /></label>{" "}
          <label>Your password <input type="password" value={sign.password} onChange={(e) => setSign({ ...sign, password: e.target.value })} /></label>{" "}
          <button onClick={() => act(async () => { await api(`/api/contracts/${sign.id}/countersign`, "POST", { typed_name: sign.name, password: sign.password }); setSign(null); setOpen(null); }, "Signed. The agreement is complete.")}>Sign</button>{" "}
          <button onClick={() => setSign(null)}>Cancel</button>
        </div>
      )}
      <h2>All agreements</h2>
      {list.length === 0 ? <p>None yet.</p> : (
        <table aria-label="Agreements">
          <thead><tr><th>Child</th><th>Agreement</th><th>Status</th><th>Sent</th><th><span className="sr-only">Open</span></th></tr></thead>
          <tbody>{list.map((c) => <tr key={c.id}><td>{c.child}</td><td>{c.title}</td><td>{SAY[c.status] ?? c.status}</td><td>{day(c.sent_at)}</td><td><button onClick={() => view(c.id)} aria-label={`Open agreement for ${c.child}`}>Open</button></td></tr>)}</tbody>
        </table>
      )}
      <h2>Wording</h2>
      <p><small>Sample wording only. Have your attorney review it, then the director approves it. Changing the words needs a new approval.</small></p>
      <table aria-label="Wording templates">
        <thead><tr><th>Name</th><th>Language</th><th>Approved</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{tpls.map((t) => (
          <tr key={t.id}><td>{t.name}{!t.active && " (off)"}</td><td>{t.language}</td><td>{t.approved ? "Yes" : "No"}</td>
            <td><button onClick={() => setEdit(t)} aria-label={`Edit wording ${t.name}`}>Edit</button>{canSign && !t.approved && <> <button onClick={() => act(() => api(`/api/contracts/templates/${t.id}/approve`, "POST"), "Approved.")} aria-label={`Approve wording ${t.name}`}>Approve</button></>}</td></tr>
        ))}</tbody>
      </table>
      <p><button onClick={() => setEdit({ id: 0, name: "", language: "en", body: "", active: true, approved: false, fields: tpls[0]?.fields ?? [] })}>New wording</button></p>
      {edit && (
        <div className="panel" role="group" aria-label="Edit wording">
          <label>Name <input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>{" "}
          <label>Language <select value={edit.language} onChange={(e) => setEdit({ ...edit, language: e.target.value })}><option value="en">English</option><option value="es">Spanish</option><option value="ar">Arabic</option></select></label>{" "}
          <label><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} /> In use</label>
          <div><label>Wording<br /><textarea rows={14} style={{ width: "100%" }} value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} /></label></div>
          <p><small>Fill-in fields: {edit.fields.map((f) => `{{${f}}}`).join(" ")}</small></p>
          <button onClick={() => act(async () => { const body = { name: edit.name, language: edit.language, body: edit.body, active: edit.active }; await (edit.id ? api(`/api/contracts/templates/${edit.id}`, "PUT", body) : api("/api/contracts/templates", "POST", body)); setEdit(null); }, "Saved. The director needs to approve changed wording.")}>Save wording</button>{" "}
          <button onClick={() => setEdit(null)}>Cancel</button>
        </div>
      )}
    </>
  );
}
