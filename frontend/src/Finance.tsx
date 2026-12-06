import { FormEvent, useEffect, useState } from "react";
import { api } from "./api";
import { label } from "./Common";

export type Summary = {
  preset: string; label: string; start: string; end: string; through: string | null;
  revenue: { total: number; cca_state: number; cca_copay: number; private: number };
  expenses: {
    total: number;
    payroll: { wages: number; employer_cost: number; total: number; employer_pct: number; people: { user_id: number; name: string; job_title: string; rate_cents: number | null; hours: number; wages_cents: number }[] };
    overheads: { total: number; by_category: Record<string, number> };
  };
  net: number;
  run_rate: RunRate;
  series: { start: string; end: string; revenue_total: number; expense_total: number; net: number; wages: number; employer_cost: number; overheads: Record<string, number> }[];
  bucket: string;
  warnings: string[];
};
type RunRate = {
  date: string; children_enrolled: number; children_billed: number; missing_billing: number;
  cca_children: number; private_children: number;
  weekly: { cca_state: number; cca_copay: number; private: number; total: number };
};
type ChildRow = { child_id: number; name: string; payer: string | null; state_cents: number | null; parent_cents: number | null; weekly_cents: number | null; since: string | null };
type Billing = { id: number; child_id: number; effective_from: string; payer: string; state_weekly_cents: number; parent_weekly_cents: number; weekly_cents: number; note: string | null };
type Expense = { id: number; name: string; category: string; amount_cents: number; recurrence: string; start_date: string; end_date: string | null; note: string | null };

export const usd = (c: number | null | undefined) =>
  c === null || c === undefined ? "" : `${c < 0 ? "-" : ""}$${(Math.abs(c) / 100).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
const usd2 = (c: number) => `$${(c / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const cents = (s: string) => Math.round(parseFloat(s || "0") * 100);
const dollars = (c: number) => (c ? (c / 100).toFixed(2) : "");
const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

const PRESETS: [string, string][] = [
  ["week", "This week"], ["last_week", "Last week"], ["month", "This month"], ["last_month", "Last month"],
  ["six_months", "Last 6 months"], ["year", "This year"], ["custom", "Custom dates"],
];

/** The three money cards (revenue, expenses, net income) with a period picker. Director and admin only. */
export function FinanceCards({ onData, heading = true }: { onData?: (s: Summary) => void; heading?: boolean }) {
  const [preset, setPreset] = useState("month");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [s, setS] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (preset === "custom" && (!from || !to)) return;
    const q = preset === "custom" ? `&start=${from}&end=${to}` : "";
    api<Summary>(`/api/finance/summary?preset=${preset}${q}`)
      .then((d) => { setS(d); setError(""); onData?.(d); })
      .catch((e) => setError((e as Error).message));
  }, [preset, from, to]);
  return (
    <section>
      {heading && <h2>Money <small>{s ? `${s.start} to ${s.through ?? s.end}` : ""}</small></h2>}
      <p>
        <label>Period <select value={preset} onChange={(e) => setPreset(e.target.value)}>
          {PRESETS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select></label>
        {preset === "custom" && (
          <>
            {" "}<label>From <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
            {" "}<label>To <input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
          </>
        )}
      </p>
      {error && <p className="error">{error}</p>}
      {s && (
        <>
          <div className="tiles money">
            <div className="tile" aria-label="Total revenue">
              <b>{usd(s.revenue.total)}</b><span>total revenue</span>
              <small>State CCA {usd(s.revenue.cca_state)}, co-pays {usd(s.revenue.cca_copay)}, private tuition {usd(s.revenue.private)}</small>
            </div>
            <div className="tile" aria-label="Total expenses">
              <b>{usd(s.expenses.total)}</b><span>total expenses</span>
              <small>Payroll {usd(s.expenses.payroll.total)}, overheads {usd(s.expenses.overheads.total)}</small>
            </div>
            <div className="tile" aria-label="Net income">
              <b className={s.net < 0 ? "error" : "ok"}>{usd(s.net)}</b><span>net income {s.net < 0 ? "(a loss)" : ""}</span>
              <small>Revenue minus all expenses including payroll</small>
            </div>
            <div className="tile" aria-label="Weekly run rate">
              <b>{usd(s.run_rate.weekly.total)}</b><span>per week from {s.run_rate.children_billed} children now</span>
              <small>{s.run_rate.cca_children} with CCA, {s.run_rate.private_children} private pay</small>
            </div>
          </div>
          {s.warnings.map((w) => <p key={w} className="note">{w}</p>)}
        </>
      )}
    </section>
  );
}

/** Finance screen: revenue per child, expenses and overheads, payroll. */
export default function Finance() {
  const [s, setS] = useState<Summary | null>(null);
  return (
    <>
      <FinanceCards onData={setS} />
      {s && <Series s={s} />}
      {s && <Payroll s={s} />}
      <ChildRevenue />
      <Expenses />
    </>
  );
}

function Series({ s }: { s: Summary }) {
  if (!s.series.length) return null;
  return (
    <section>
      <h2>Revenue and expenses by {s.bucket}</h2>
      <table>
        <caption className="sr-only">Revenue, expenses and net income for each {s.bucket} in the period</caption>
        <thead><tr><th>{s.bucket === "month" ? "Month" : "Week"}</th><th className="num">Revenue</th><th className="num">Payroll</th><th className="num">Overheads</th><th className="num">Net income</th></tr></thead>
        <tbody>
          {s.series.map((r) => (
            <tr key={r.start}>
              <td>{r.start} to {r.end}</td><td className="num">{usd(r.revenue_total)}</td>
              <td className="num">{usd(r.wages + r.employer_cost)}</td>
              <td className="num">{usd(Object.values(r.overheads).reduce((a, b) => a + b, 0))}</td>
              <td className={`num ${r.net < 0 ? "error" : ""}`}>{usd(r.net)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr><th>Total</th><th className="num">{usd(s.revenue.total)}</th><th className="num">{usd(s.expenses.payroll.total)}</th><th className="num">{usd(s.expenses.overheads.total)}</th><th className="num">{usd(s.net)}</th></tr>
        </tfoot>
      </table>
    </section>
  );
}

function Payroll({ s }: { s: Summary }) {
  const p = s.expenses.payroll;
  return (
    <section>
      <h2>Payroll <small>estimated from the time clock</small></h2>
      <p>Wages {usd2(p.wages)} plus employer costs {usd2(p.employer_cost)} ({p.employer_pct}% of wages) is {usd2(p.total)}. Hours and overtime follow the time clock rules; overtime is paid at the overtime rate. This is an estimate, not the Gusto total.</p>
      {p.people.length === 0 ? <p>No clocked hours in this period.</p> : (
        <table>
          <caption className="sr-only">Hours and wages by person for the period</caption>
          <thead><tr><th>Person</th><th>Role</th><th className="num">Hours</th><th className="num">Hourly rate</th><th className="num">Wages</th></tr></thead>
          <tbody>
            {p.people.map((x) => (
              <tr key={x.user_id}><td>{x.name}</td><td>{label(x.job_title)}</td><td className="num">{x.hours}</td><td className="num">{x.rate_cents === null ? "no rate" : usd2(x.rate_cents)}</td><td className="num">{usd2(x.wages_cents)}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      <p>People who do not clock in (for example the director) are not in this table. Enter their salary under overheads as "Salaries not on the time clock".</p>
    </section>
  );
}

function ChildRevenue() {
  const [data, setData] = useState<{ date: string; rows: ChildRow[]; totals: RunRate } | null>(null);
  const [editing, setEditing] = useState<ChildRow | null>(null);
  const [history, setHistory] = useState<Billing[]>([]);
  const [payer, setPayer] = useState("cca");
  const [state, setState] = useState("");
  const [parent, setParent] = useState("");
  const [from, setFrom] = useState(todayIso());
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => { api<typeof data>("/api/finance/children").then(setData).catch((e) => setMsg((e as Error).message)); };
  useEffect(load, []);
  const open = (r: ChildRow) => {
    setEditing(r); setPayer(r.payer ?? "cca"); setState(dollars(r.state_cents ?? 0)); setParent(dollars(r.parent_cents ?? 0));
    setFrom(todayIso()); setNote(""); setMsg("");
    api<Billing[]>(`/api/finance/children/${r.child_id}/billing`).then(setHistory).catch(() => setHistory([]));
  };
  async function save(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    try {
      await api("/api/finance/billing", "POST", { child_id: editing.child_id, effective_from: from, payer, state_weekly_cents: payer === "cca" ? cents(state) : 0, parent_weekly_cents: cents(parent), note: note || null });
      setMsg(`Saved amounts for ${editing.name} from ${from}`);
      setEditing(null); load();
    } catch (err) { setMsg((err as Error).message); }
  }
  async function remove(b: Billing) {
    try { await api(`/api/finance/billing/${b.id}`, "DELETE"); setMsg("Record removed"); if (editing) open(editing); load(); } catch (err) { setMsg((err as Error).message); }
  }
  const t = data?.totals;
  return (
    <section>
      <h2>Revenue by child <small>weekly, as of {data?.date}</small></h2>
      {msg && <p role="status">{msg}</p>}
      {t && (
        <p>
          {t.children_enrolled} children enrolled: {t.cca_children} with CCA (state {usd(t.weekly.cca_state)} + co-pays {usd(t.weekly.cca_copay)}) and {t.private_children} paying privately ({usd(t.weekly.private)}).
          Total per week <strong>{usd(t.weekly.total)}</strong>.{t.missing_billing > 0 && <span className="error"> {t.missing_billing} children have no amounts yet.</span>}
        </p>
      )}
      {data && (
        <table>
          <caption className="sr-only">Weekly revenue for each enrolled child</caption>
          <thead><tr><th>Child</th><th>Pays by</th><th className="num">State (CCA)</th><th className="num">Parent</th><th className="num">Per week</th><th>Since</th><th /></tr></thead>
          <tbody>
            {data.rows.map((r) => (
              <tr key={r.child_id}>
                <td>{r.name}</td>
                <td>{r.payer === null ? <span className="badge missing">no amounts</span> : r.payer === "cca" ? "CCA + co-pay" : "Private tuition"}</td>
                <td className="num">{r.payer === "cca" ? usd(r.state_cents) : ""}</td><td className="num">{usd(r.parent_cents)}</td>
                <td className="num">{usd(r.weekly_cents)}</td><td>{r.since ?? ""}</td>
                <td><button onClick={() => open(r)}>Set amounts: {r.name}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing && (
        <form onSubmit={save} className="panel">
          <h3>Weekly amounts for {editing.name}</h3>
          <p><small>A change applies from the start date and keeps the earlier amounts for past weeks.</small></p>
          <label>Pays by <select value={payer} onChange={(e) => setPayer(e.target.value)}>
            <option value="cca">Child Care Assistance (state + co-pay)</option><option value="private">Private tuition</option>
          </select></label>{" "}
          {payer === "cca" && <label>State CCA per week ($ <input type="number" min="0" step="0.01" value={state} onChange={(e) => setState(e.target.value)} required />)</label>}{" "}
          <label>{payer === "cca" ? "Parent co-pay per week" : "Tuition per week"} ($ <input type="number" min="0" step="0.01" value={parent} onChange={(e) => setParent(e.target.value)} required />)</label>{" "}
          <label>Starting <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} required /></label>{" "}
          <label>Note <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} /></label>{" "}
          <button type="submit">Save amounts</button> <button type="button" onClick={() => setEditing(null)}>Cancel</button>
          {history.length > 0 && (
            <>
              <h4>Earlier records</h4>
              <ul>
                {history.map((b) => (
                  <li key={b.id}>From {b.effective_from}: {b.payer === "cca" ? `state ${usd2(b.state_weekly_cents)} + co-pay ${usd2(b.parent_weekly_cents)}` : `tuition ${usd2(b.parent_weekly_cents)}`} a week {b.note ? `(${b.note})` : ""} <button type="button" onClick={() => remove(b)}>Remove record from {b.effective_from}</button></li>
                ))}
              </ul>
            </>
          )}
        </form>
      )}
    </section>
  );
}

const REPEAT: Record<string, string> = { none: "One time", weekly: "Every week", monthly: "Every month", yearly: "Every year" };

function Expenses() {
  const [items, setItems] = useState<Expense[]>([]);
  const [cats, setCats] = useState<string[]>([]);
  const [editId, setEditId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [repeat, setRepeat] = useState("monthly");
  const [start, setStart] = useState(todayIso());
  const [end, setEnd] = useState("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => {
    api<{ items: Expense[]; categories: string[] }>("/api/finance/expenses").then((d) => { setItems(d.items); setCats(d.categories); setCategory((c) => c || d.categories[0] || ""); }).catch((e) => setMsg((e as Error).message));
  };
  useEffect(load, []);
  const reset = () => { setEditId(null); setName(""); setAmount(""); setEnd(""); setNote(""); setStart(todayIso()); };
  async function save(e: FormEvent) {
    e.preventDefault();
    const body = { name, category, amount_cents: cents(amount), recurrence: repeat, start_date: start, end_date: repeat === "none" ? null : end || null, note: note || null };
    try {
      if (editId) await api(`/api/finance/expenses/${editId}`, "PUT", body); else await api("/api/finance/expenses", "POST", body);
      setMsg(editId ? "Expense updated" : "Expense added"); reset(); load();
    } catch (err) { setMsg((err as Error).message); }
  }
  const edit = (x: Expense) => { setEditId(x.id); setName(x.name); setCategory(x.category); setAmount(dollars(x.amount_cents)); setRepeat(x.recurrence); setStart(x.start_date); setEnd(x.end_date ?? ""); setNote(x.note ?? ""); };
  async function remove(x: Expense) {
    try { await api(`/api/finance/expenses/${x.id}`, "DELETE"); setMsg(`Removed ${x.name}`); if (editId === x.id) reset(); load(); } catch (err) { setMsg((err as Error).message); }
  }
  return (
    <section>
      <h2>Expenses and overheads</h2>
      <p>Rent, utilities, food, supplies, insurance and anything else the center pays. Payroll for clocked staff is worked out for you and is not entered here.</p>
      {msg && <p role="status">{msg}</p>}
      <form onSubmit={save} className="panel">
        <h3>{editId ? "Change expense" : "Add an expense"}</h3>
        <label>What <input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} required /></label>{" "}
        <label>Category <select value={category} onChange={(e) => setCategory(e.target.value)}>
          {[...new Set([...cats, category].filter(Boolean))].map((c) => <option key={c}>{c}</option>)}
        </select></label>{" "}
        <label>Amount ($ <input type="number" min="0.01" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} required />)</label>{" "}
        <label>Repeats <select value={repeat} onChange={(e) => setRepeat(e.target.value)}>
          {Object.entries(REPEAT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select></label>{" "}
        <label>{repeat === "none" ? "Date" : "Starting"} <input type="date" value={start} onChange={(e) => setStart(e.target.value)} required /></label>{" "}
        {repeat !== "none" && <label>Ends (optional) <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>}{" "}
        <label>Note <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} /></label>{" "}
        <button type="submit">{editId ? "Save changes" : "Add expense"}</button>{editId && <> <button type="button" onClick={reset}>Cancel</button></>}
      </form>
      {items.length === 0 ? <p>No expenses entered yet.</p> : (
        <table>
          <caption className="sr-only">Expenses and overheads</caption>
          <thead><tr><th>What</th><th>Category</th><th className="num">Amount</th><th>Repeats</th><th>From</th><th>Until</th><th /></tr></thead>
          <tbody>
            {items.map((x) => (
              <tr key={x.id}>
                <td>{x.name}{x.note ? <><br /><small>{x.note}</small></> : null}</td><td>{x.category}</td><td className="num">{usd2(x.amount_cents)}</td>
                <td>{REPEAT[x.recurrence]}</td><td>{x.start_date}</td><td>{x.end_date ?? ""}</td>
                <td><button onClick={() => edit(x)}>Edit {x.name}</button> <button onClick={() => remove(x)}>Remove {x.name}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
