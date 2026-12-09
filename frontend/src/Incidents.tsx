import { useEffect, useState } from "react";
import { api, User } from "./api";

type Inc = {
  id: number; child_id: number; child: string; occurred_at: string; location: string | null; category: string; severity: string;
  description: string; action_taken: string | null; medical_attention: boolean; reported_by: string; parent_notified_at: string | null;
  parent_notified_how: string | null; shared_with_parent: boolean; parent_ack_at: string | null; follow_up: string | null; status: string; notice_overdue: boolean;
};
type Kid = { child_id: number; name: string };
const when = (iso: string) => new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export default function Incidents({ user }: { user: User }) {
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const [rows, setRows] = useState<Inc[]>([]);
  const [kids, setKids] = useState<Kid[]>([]);
  const [form, setForm] = useState({ child_id: "", category: "injury", severity: "minor", location: "", description: "", action_taken: "", medical_attention: false });
  const [showForm, setShowForm] = useState(false);
  const [how, setHow] = useState<Record<number, string>>({});
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const load = () => api<Inc[]>("/api/incidents?days=60").then(setRows).catch((e) => setError((e as Error).message));
  useEffect(() => {
    load();
    api<{ children: Kid[] }>("/api/attendance/board").then((b) => setKids(b.children)).catch(() => undefined);
  }, []);
  async function create() {
    setError(""); setNote("");
    try {
      await api("/api/incidents", "POST", { ...form, child_id: Number(form.child_id), location: form.location || null, action_taken: form.action_taken || null });
      setNote("Report saved. Now tell the parent and record it below."); setShowForm(false); setForm({ ...form, description: "", action_taken: "", location: "", medical_attention: false }); load();
    } catch (e) { setError((e as Error).message); }
  }
  async function notice(i: Inc, share: boolean) {
    setError(""); setNote("");
    try { await api(`/api/incidents/${i.id}/notice`, "POST", { how: how[i.id] || (share ? "portal" : "in_person"), share }); setNote("Saved."); load(); }
    catch (e) { setError((e as Error).message); }
  }
  async function close(i: Inc) {
    try { await api(`/api/incidents/${i.id}/close`, "POST", {}); load(); } catch (e) { setError((e as Error).message); }
  }
  const late = rows.filter((r) => r.notice_overdue);
  return (
    <>
      <h1>Incident and safety reports</h1>
      {late.length > 0 && <p className="error" role="alert"><strong>Parent not told yet:</strong> {late.map((r) => r.child).join(", ")}. Please tell the family and record it.</p>}
      <p><button onClick={() => setShowForm(!showForm)}>{showForm ? "Cancel" : "New report"}</button></p>
      {showForm && (
        <div className="panel" role="group" aria-label="New incident report">
          <div><label>Child <select value={form.child_id} onChange={(e) => setForm({ ...form, child_id: e.target.value })}><option value="">Choose a child</option>{kids.map((k) => <option key={k.child_id} value={k.child_id}>{k.name}</option>)}</select></label></div>
          <div>
            <label>Type <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{["injury", "illness", "behavior", "safety", "other"].map((c) => <option key={c}>{c}</option>)}</select></label>{" "}
            <label>How serious <select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>{["minor", "moderate", "serious"].map((c) => <option key={c}>{c}</option>)}</select></label>{" "}
            <label>Where <input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /></label>
          </div>
          <div><label>What happened<br /><textarea rows={3} style={{ width: "100%" }} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label></div>
          <div><label>What you did<br /><textarea rows={2} style={{ width: "100%" }} value={form.action_taken} onChange={(e) => setForm({ ...form, action_taken: e.target.value })} /></label></div>
          <label><input type="checkbox" checked={form.medical_attention} onChange={(e) => setForm({ ...form, medical_attention: e.target.checked })} /> Medical attention was needed</label>
          <p><small>Write only about this child. Do not use other children's names.</small></p>
          <button onClick={create} disabled={!form.child_id || form.description.trim().length < 5}>Save report</button>
        </div>
      )}
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      {rows.length === 0 ? <p>No reports in the last 60 days.</p> : (
        <table aria-label="Incident reports">
          <thead><tr><th>When</th><th>Child</th><th>Type</th><th>What happened</th><th>Parent</th><th>Actions</th></tr></thead>
          <tbody>{rows.map((i) => (
            <tr key={i.id} className={i.notice_overdue ? "overdue" : ""}>
              <td>{when(i.occurred_at)}</td><td>{i.child}</td><td>{i.category}, {i.severity}{i.medical_attention ? ", medical" : ""}</td>
              <td>{i.description}{i.action_taken && <><br /><small>Action: {i.action_taken}</small></>}<br /><small>By {i.reported_by}</small></td>
              <td>{i.parent_notified_at ? <>Told ({i.parent_notified_how}){i.shared_with_parent ? i.parent_ack_at ? ", read" : ", not read yet" : ", not in portal"}</> : "Not told yet"}</td>
              <td>
                {i.status === "open" && (
                  <>
                    <select aria-label={`How you told the parent of ${i.child}`} value={how[i.id] ?? ""} onChange={(e) => setHow({ ...how, [i.id]: e.target.value })}>
                      <option value="">How</option>{["in_person", "phone", "portal", "email"].map((h) => <option key={h} value={h}>{h.replace("_", " ")}</option>)}
                    </select>{" "}
                    <button onClick={() => notice(i, true)}>Tell parent and show in portal</button>{" "}
                    {!i.parent_notified_at && <button onClick={() => notice(i, false)}>Told them, keep private</button>}
                    {manager && i.parent_notified_at && <> <button onClick={() => close(i)}>Close report</button></>}
                  </>
                )}
                {i.status === "closed" && "Closed"}
              </td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}
