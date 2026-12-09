import { useEffect, useState } from "react";
import { api, User } from "./api";

type Row = { room_id: number; room: string; meal: string; label: string; status: "ok" | "incomplete" | "not_recorded"; menu: string | null; components: string[]; children_served: number | null; missing_components: string[] };
type Month = { month: string; per_meal: Record<string, { records: number; meals_served: number }>; total_meals_served: number; incomplete_records: number; note: string };
const COMP: [string, string][] = [["milk", "Milk"], ["fruit_veg", "Fruit or vegetable"], ["grain", "Grain"], ["protein", "Protein"]];
const SAY = { ok: "Recorded", incomplete: "Missing parts", not_recorded: "Not recorded" };

export default function Meals({ user }: { user: User }) {
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const [rows, setRows] = useState<Row[]>([]);
  const [open, setOpen] = useState<Row | null>(null);
  const [menu, setMenu] = useState(""); const [comps, setComps] = useState<string[]>([]); const [count, setCount] = useState("");
  const [month, setMonth] = useState<Month | null>(null);
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const load = () => api<{ rows: Row[] }>("/api/care/meals").then((r) => setRows(r.rows)).catch((e) => setError((e as Error).message));
  useEffect(() => { load(); }, []);
  const pick = (r: Row) => { setOpen(r); setMenu(r.menu ?? ""); setComps(r.components); setCount(r.children_served == null ? "" : String(r.children_served)); setNote(""); setError(""); };
  async function save() {
    if (!open) return;
    setError(""); setNote("");
    try {
      const r = await api<{ missing_components: string[] }>("/api/care/meals", "POST", { meal: open.meal, room_id: open.room_id, menu, components: comps, children_served: count === "" ? null : Number(count) });
      setNote(r.missing_components.length ? `Saved, but missing: ${r.missing_components.join(", ")}` : "Saved."); setOpen(null); load();
    } catch (e) { setError((e as Error).message); }
  }
  async function showMonth() {
    const d = new Date();
    setMonth(await api<Month>(`/api/care/meals/month?year=${d.getFullYear()}&month=${d.getMonth() + 1}`));
  }
  return (
    <>
      <h1>Meals served (CACFP)</h1>
      <p>Record what was served at each meal and snack. Leave the number blank to use who is checked in.</p>
      <table aria-label="Meals today">
        <thead><tr><th>Room</th><th>Meal</th><th>Status</th><th>Served</th><th><span className="sr-only">Record</span></th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={`${r.room_id}-${r.meal}`} className={r.status === "incomplete" ? "overdue" : ""}>
            <td>{r.room}</td><td>{r.label}</td><td>{SAY[r.status]}{r.missing_components.length ? ` (missing ${r.missing_components.join(", ")})` : ""}</td>
            <td>{r.menu ?? ""}{r.children_served != null ? ` · ${r.children_served} children` : ""}</td>
            <td><button onClick={() => pick(r)} aria-label={`${r.status === "not_recorded" ? "Record" : "Edit"} ${r.label} for ${r.room}`}>{r.status === "not_recorded" ? "Record" : "Edit"}</button></td>
          </tr>
        ))}</tbody>
      </table>
      {open && (
        <div className="panel" role="group" aria-label={`${open.label} in ${open.room}`}>
          <strong>{open.label}, {open.room}</strong>
          <div><label>What was served<br /><input style={{ width: "100%" }} value={menu} onChange={(e) => setMenu(e.target.value)} /></label></div>
          <fieldset><legend>Parts of the meal that were served</legend>
            {COMP.map(([k, l]) => <label key={k} style={{ marginRight: 12 }}><input type="checkbox" checked={comps.includes(k)} onChange={(e) => setComps(e.target.checked ? [...comps, k] : comps.filter((x) => x !== k))} /> {l}</label>)}
          </fieldset>
          <label>Children served <input type="number" min={0} value={count} onChange={(e) => setCount(e.target.value)} style={{ width: 80 }} /></label>{" "}
          <button onClick={save}>Save</button> <button onClick={() => setOpen(null)}>Cancel</button>
        </div>
      )}
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      {manager && <p><button onClick={showMonth}>Show this month's totals</button></p>}
      {month && (
        <section aria-label="Monthly totals">
          <h2>Totals for {month.month}</h2>
          <p>Meals served: <strong>{month.total_meals_served}</strong> · Records with missing parts: <strong>{month.incomplete_records}</strong></p>
          <ul>{Object.entries(month.per_meal).map(([m, v]) => <li key={m}>{m.replace("_", " ")}: {v.meals_served} meals over {v.records} records</li>)}</ul>
          <small>{month.note}</small>
        </section>
      )}
    </>
  );
}
