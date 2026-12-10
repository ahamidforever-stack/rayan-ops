import { useEffect, useMemo, useState } from "react";
import { api, User } from "./api";

type S = { key: string; value: unknown; scope: string; description: string; needs_director_confirmation: boolean };

/** Topic groups, first match wins. Keeps 100+ settings findable. */
const GROUPS: [string, RegExp][] = [
  ["Messages and quiet hours", /^(test_mode|sender_|quiet_|urgent_|max_messages|sms_|public_base_url|parent_message|review_|message_reply|push_|director_display|center_legal)/],
  ["Parent app and families", /^(announcement_|absence_|pickup_|family_|photo_|portal_|parent_checkin|physical_|contract_|primary_caregiver)/],
  ["Billing and payments", /^(payments_|invoice_|autopay_|expense_|payroll_employer)/],
  ["Staff hours, breaks and pay", /^(max_weekly|part_time|full_time|break_|overtime|payroll_|late_grace|open_entry|punch_|pin_|kiosk_|min_punch|shift_templates|lead_teacher|certificate_|training_|expiry_)/],
  ["Rooms, ratios and scheduling", /^(licensed_capacity|open_time|close_time|min_adults|block_minutes|toddler_|combined_room|room_move|solver_|adult_gap|overstaff_|hiring_lead)/],
  ["Enrollment, leads and waitlist", /^(followup_|cca_|waitlist_|rate_sheet|tour_webhook|digest_)/],
  ["Forecast", /^(forecast_|alert_scenario)/],
  ["Daily tasks and safety", /^(task_|incident_|cacfp_)/],
  ["System", /^(timezone|backup_|calendar_|google_)/],
];
const groupOf = (k: string) => GROUPS.find(([, re]) => re.test(k))?.[0] ?? "Other";
const title = (k: string) => { const t = k.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };

export default function Settings({ user }: { user: User }) {
  const [rows, setRows] = useState<S[]>([]);
  const [only, setOnly] = useState(false);
  const [find, setFind] = useState("");
  const [text, setText] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const load = () => api<S[]>("/api/settings").then(setRows).catch((e) => setMsg((e as Error).message));
  useEffect(() => { load(); }, []);
  const canEdit = (s: S) => user.role === "admin" || (user.role === "director" && s.scope !== "system");
  const current = (s: S) => text[s.key] ?? (typeof s.value === "string" ? s.value : JSON.stringify(s.value));
  const save = async (s: S, raw?: string) => {
    let value: unknown;
    if (raw !== undefined) { try { value = JSON.parse(raw); } catch { value = raw; } }
    else if (typeof s.value === "boolean") value = text[s.key] === "true";
    else if (typeof s.value === "number") { value = Number(current(s)); if (Number.isNaN(value)) { setMsg(`${title(s.key)}: please enter a number.`); return; } }
    else if (typeof s.value === "string") value = current(s);
    else { try { value = JSON.parse(current(s)); } catch { setMsg(`${title(s.key)}: that is not valid. Lists use [ ] and names need quotes.`); return; } }
    try { await api(`/api/settings/${s.key}`, "PUT", { value }); setMsg(`Saved ${title(s.key).toLowerCase()}.`); setText((o) => { const n = { ...o }; delete n[s.key]; return n; }); load(); }
    catch (e) { setMsg((e as Error).message); }
  };
  const waiting = rows.filter((s) => s.needs_director_confirmation).length;
  const grouped = useMemo(() => {
    const q = find.trim().toLowerCase();
    const m = new Map<string, S[]>();
    for (const s of rows) {
      if (only && !s.needs_director_confirmation) continue;
      if (q && !(s.key.includes(q.replace(/ /g, "_")) || s.description.toLowerCase().includes(q) || title(s.key).toLowerCase().includes(q))) continue;
      const g = groupOf(s.key); m.set(g, [...(m.get(g) ?? []), s]);
    }
    return [...GROUPS.map(([g]) => g), "Other"].filter((g) => m.has(g)).map((g) => [g, m.get(g) as S[]] as const);
  }, [rows, only, find]);
  const input = (s: S) => {
    const dis = !canEdit(s); const label = `Value of ${s.key}`;
    if (typeof s.value === "boolean") return (
      <label><input type="checkbox" aria-label={label} disabled={dis} checked={(text[s.key] ?? String(s.value)) === "true"} onChange={(e) => setText({ ...text, [s.key]: String(e.target.checked) })} /> {(text[s.key] ?? String(s.value)) === "true" ? "On" : "Off"}</label>
    );
    if (typeof s.value === "number") return <input type="number" step="any" aria-label={label} disabled={dis} value={current(s)} onChange={(e) => setText({ ...text, [s.key]: e.target.value })} />;
    if (typeof s.value === "string") return <input aria-label={label} disabled={dis} value={current(s)} size={Math.min(40, Math.max(10, current(s).length))} onChange={(e) => setText({ ...text, [s.key]: e.target.value })} />;
    return <textarea aria-label={label} disabled={dis} rows={Math.min(8, Math.max(2, current(s).length / 40))} cols={40} value={current(s)} onChange={(e) => setText({ ...text, [s.key]: e.target.value })} />;
  };
  return (
    <section>
      <h2>Settings</h2>
      <p>Every business number lives here, grouped by topic. Items marked <b>Needs your confirmation</b> are starting guesses. Press <b>Confirm as is</b> to accept one, or change the value and press <b>Save</b>. Changes are recorded in the audit log.</p>
      <p className="ok" role="status">{msg}</p>
      <p>
        <label>Find a setting <input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="for example ratio, quiet, invoice" /></label>{" "}
        <label><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Show only items that need confirmation ({waiting})</label>
      </p>
      {grouped.length === 0 && <p>No settings match.</p>}
      {grouped.map(([g, list], i) => (
        <details key={g} open={i === 0 || only || !!find}>
          <summary><b>{g}</b> ({list.length}{list.some((s) => s.needs_director_confirmation) ? `, ${list.filter((s) => s.needs_director_confirmation).length} to confirm` : ""})</summary>
          <table aria-label={g}>
            <thead><tr><th>Setting</th><th>What it does</th><th>Value</th><th /></tr></thead>
            <tbody>
              {list.map((s) => (
                <tr key={s.key} className={s.needs_director_confirmation ? "overdue" : ""}>
                  <td>{title(s.key)}<br /><small><code>{s.key}</code></small>{s.needs_director_confirmation && <><br /><span className="badge">Needs your confirmation</span></>}</td>
                  <td>{s.description}</td>
                  <td>{input(s)}</td>
                  <td>
                    {canEdit(s) && <button onClick={() => save(s)}>Save</button>}{" "}
                    {s.needs_director_confirmation && user.role === "director" && canEdit(s) && <button onClick={() => save(s, JSON.stringify(s.value))}>Confirm as is</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
    </section>
  );
}
