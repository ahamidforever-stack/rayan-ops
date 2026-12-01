import { useEffect, useState } from "react";
import { api, User } from "./api";

type S = { key: string; value: unknown; scope: string; description: string; needs_director_confirmation: boolean };

export default function Settings({ user }: { user: User }) {
  const [rows, setRows] = useState<S[]>([]);
  const [only, setOnly] = useState(false);
  const [text, setText] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const load = () => api<S[]>("/api/settings").then(setRows).catch((e) => setMsg((e as Error).message));
  useEffect(() => { load(); }, []);
  const canEdit = (s: S) => user.role === "admin" || (user.role === "director" && s.scope !== "system");
  const save = async (s: S, raw?: string) => {
    const t = raw ?? text[s.key] ?? JSON.stringify(s.value);
    let value: unknown;
    try { value = JSON.parse(t); } catch { setMsg(`${s.key}: that is not a valid value. Text needs quotes, lists use [ ], yes or no is true or false.`); return; }
    try { await api(`/api/settings/${s.key}`, "PUT", { value }); setMsg(`Saved ${s.key}.`); setText((o) => { const n = { ...o }; delete n[s.key]; return n; }); load(); }
    catch (e) { setMsg((e as Error).message); }
  };
  const shown = rows.filter((s) => !only || s.needs_director_confirmation);
  const waiting = rows.filter((s) => s.needs_director_confirmation).length;
  return (
    <section>
      <h2>Settings</h2>
      <p>Every business number lives here: ratios, hours, thresholds, quiet hours and more. Items marked <b>Needs your confirmation</b> are starting guesses. Press <b>Confirm as is</b> to accept one, or change the value and press <b>Save</b>. Changes are recorded in the audit log.</p>
      <p className="ok" role="status">{msg}</p>
      <label><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Show only items that need confirmation ({waiting})</label>
      <table>
        <thead><tr><th>Setting</th><th>What it does</th><th>Value</th><th /></tr></thead>
        <tbody>
          {shown.map((s) => (
            <tr key={s.key} className={s.needs_director_confirmation ? "overdue" : ""}>
              <td><code>{s.key}</code>{s.needs_director_confirmation && <><br /><span className="badge">Needs your confirmation</span></>}</td>
              <td>{s.description}</td>
              <td>
                <input aria-label={`Value of ${s.key}`} value={text[s.key] ?? JSON.stringify(s.value)} disabled={!canEdit(s)} size={Math.min(40, Math.max(8, (text[s.key] ?? JSON.stringify(s.value)).length))} onChange={(e) => setText({ ...text, [s.key]: e.target.value })} />
              </td>
              <td>
                {canEdit(s) && <button onClick={() => save(s)}>Save</button>}{" "}
                {s.needs_director_confirmation && user.role === "director" && canEdit(s) && <button onClick={() => save(s, JSON.stringify(s.value))}>Confirm as is</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
