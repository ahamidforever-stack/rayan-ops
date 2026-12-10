import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

type Inc = {
  id: number; child: string; occurred_at: string; category: string; severity: string; description: string; action_taken: string | null;
  medical_attention: boolean; reported_by: string; parent_notified_at: string | null; parent_notified_how: string | null;
  shared_with_parent: boolean; parent_ack_at: string | null; status: string; notice_overdue: boolean;
};
type Kid = { child_id: number; name: string };
const when = (iso: string) => new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const HOW: [string, string][] = [["in_person", "In person"], ["phone", "Phone"], ["portal", "In the app"], ["email", "Email"]];

function Chips({ label, options, value, onChange }: { label: string; options: [string, string][]; value: string; onChange: (v: string) => void }) {
  return (
    <div>
      <span id={`l-${label}`}>{label}</span>
      <div className="chips" role="radiogroup" aria-labelledby={`l-${label}`}>
        {options.map(([k, l]) => <button key={k} type="button" role="radio" aria-checked={value === k} className={value === k ? "chip on" : "chip"} onClick={() => onChange(k)}>{l}</button>)}
      </div>
    </div>
  );
}

export default function StaffIncidents() {
  const [rows, setRows] = useState<Inc[]>([]);
  const [kids, setKids] = useState<Kid[]>([]);
  const [show, setShow] = useState(false);
  const [form, setForm] = useState({ child_id: "", category: "injury", severity: "minor", location: "", description: "", action_taken: "", medical_attention: false });
  const [how, setHow] = useState<Record<number, string>>({});
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<Inc[]>("/api/incidents?days=14").then(setRows).catch((e) => setError((e as Error).message)), []);
  useEffect(() => { load(); api<{ children: Kid[] }>("/api/attendance/board").then((b) => setKids(b.children)).catch(() => undefined); }, [load]);
  async function run(fn: () => Promise<unknown>, ok: string) {
    if (busy) return;
    setBusy(true); setError(""); setNote("");
    try { await fn(); setNote(ok); await load(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const create = () => run(async () => {
    await api("/api/incidents", "POST", { ...form, child_id: Number(form.child_id), location: form.location || null, action_taken: form.action_taken || null });
    setShow(false); setForm({ ...form, description: "", action_taken: "", location: "", medical_attention: false });
  }, "Report saved. Now tell the parent and record it below.");
  const late = rows.filter((r) => r.notice_overdue);
  return (
    <section>
      <h2>Incidents</h2>
      {late.length > 0 && <p className="error" role="alert"><strong>Parent not told yet:</strong> {late.map((r) => r.child).join(", ")}. Please tell the family and record it.</p>}
      <p><button onClick={() => setShow(!show)}>{show ? "Cancel" : "New report"}</button></p>
      {show && (
        <div className="panel" role="group" aria-label="New incident report">
          <label>Child<br /><select value={form.child_id} onChange={(e) => setForm({ ...form, child_id: e.target.value })}><option value="">Choose a child</option>{kids.map((k) => <option key={k.child_id} value={k.child_id}>{k.name}</option>)}</select></label>
          <Chips label="Type" options={["injury", "illness", "behavior", "safety", "other"].map((c) => [c, c[0].toUpperCase() + c.slice(1)] as [string, string])} value={form.category} onChange={(v) => setForm({ ...form, category: v })} />
          <Chips label="How serious" options={[["minor", "Minor"], ["moderate", "Moderate"], ["serious", "Serious"]]} value={form.severity} onChange={(v) => setForm({ ...form, severity: v })} />
          <label>Where<br /><input value={form.location} maxLength={120} onChange={(e) => setForm({ ...form, location: e.target.value })} /></label>
          <label>What happened<br /><textarea rows={4} maxLength={1500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
          <label>What you did<br /><textarea rows={3} maxLength={1000} value={form.action_taken} onChange={(e) => setForm({ ...form, action_taken: e.target.value })} /></label>
          <label className="pick"><input type="checkbox" checked={form.medical_attention} onChange={(e) => setForm({ ...form, medical_attention: e.target.checked })} /> Medical attention was needed</label>
          <p><small>Write only about this child. Do not use other children's names. For a serious injury, call the family and the director first.</small></p>
          <button disabled={busy || !form.child_id || form.description.trim().length < 5} onClick={create}>Save report</button>
        </div>
      )}
      <p className="ok" role="status">{note}</p>
      <p className="error" role="alert">{error}</p>
      {rows.length === 0 ? <p>No reports in the last 14 days.</p> : (
        <ul className="kids">
          {rows.map((i) => (
            <li key={i.id} className={`kid ${i.notice_overdue ? "late" : ""}`}>
              <div className="kidhead"><strong>{i.child}</strong> <span className="badge">{i.category}, {i.severity}</span>{i.medical_attention && <span className="badge bad">Medical</span>}</div>
              <small>{when(i.occurred_at)} · by {i.reported_by}</small>
              <p>{i.description}{i.action_taken && <><br /><small>Action: {i.action_taken}</small></>}</p>
              <p><small>{i.parent_notified_at ? `Parent told (${i.parent_notified_how})${i.shared_with_parent ? (i.parent_ack_at ? ", read" : ", not read yet") : ", not in the app"}` : "Parent not told yet"}</small></p>
              {i.status === "open" && (
                <>
                  <Chips label={`How you told the parent of ${i.child}`} options={HOW} value={how[i.id] ?? ""} onChange={(v) => setHow({ ...how, [i.id]: v })} />
                  <div className="kidact">
                    <button disabled={busy} onClick={() => run(() => api(`/api/incidents/${i.id}/notice`, "POST", { how: how[i.id] || "portal", share: true }), "Saved.")}>Tell parent and show in the app</button>
                  </div>
                  {!i.parent_notified_at && <div className="kidact"><button className="secondary" disabled={busy} onClick={() => run(() => api(`/api/incidents/${i.id}/notice`, "POST", { how: how[i.id] || "in_person", share: false }), "Saved.")}>Told them, keep private</button></div>}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
