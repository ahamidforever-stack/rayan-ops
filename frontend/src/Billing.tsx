import { useEffect, useState } from "react";
import { api } from "./api";

type Row = { id: number; number: string | null; child: string; child_id: number; billed_to: string; status: string; raw_status: string; period_start: string | null; period_end: string | null; due_date: string; family_total: number; family_paid: number; family_balance: number; state_total: number; state_outstanding: number };
type Pay = { id: number; kind: string; payer: string; amount_cents: number; method: string; received_on: string; reference: string | null; needs_review: boolean; voided: boolean; online: boolean };
type Detail = Row & { lines: { id: number; description: string; amount_cents: number; payer: string }[]; payments: Pay[]; autopay_attempts: { on: string; status: string; amount_cents: number; error: string | null }[] };
type Summary = { open_invoices: number; family_outstanding: number; family_overdue: number; state_outstanding: number; collected_30_days: number; payments_provider: string };
type Kid = { id: number; name: string };
type Sched = { default: string; children: { id: number; name: string; frequency: string | null; effective: string }[] };
type AP = { guardian_id: number; guardian: string; brand: string | null; last4: string | null };

const usd = (c: number) => `${c < 0 ? "-" : ""}$${(Math.abs(c) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const cents = (v: string) => Math.round(parseFloat(v || "0") * 100);
const SAY: Record<string, string> = { draft: "Draft", open: "Open", partial: "Partly paid", overdue: "Past due", paid: "Paid", void: "Cancelled" };
const day = (iso: string | null) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" }) : "");

function lastMonday(): string {
  const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function Billing() {
  const [sum, setSum] = useState<Summary | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<Detail | null>(null);
  const [kids, setKids] = useState<Kid[]>([]);
  const [period, setPeriod] = useState(lastMonday());
  const [freq, setFreq] = useState("weekly");
  const [sched, setSched] = useState<Sched | null>(null);
  const [autos, setAutos] = useState<AP[]>([]);
  const [pay, setPay] = useState({ amount: "", method: "check", reference: "" });
  const [fee, setFee] = useState({ child_id: "", description: "", amount: "" });
  const [line, setLine] = useState({ description: "", amount: "", payer: "family" });
  const [review, setReview] = useState<{ id: number; invoice_number: string | null; amount_cents: number }[]>([]);
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const load = () => {
    api<Summary>("/api/billing/summary").then(setSum).catch((e) => setError((e as Error).message));
    api<Row[]>(`/api/billing/invoices${filter ? `?status=${filter}` : ""}`).then(setRows).catch(() => undefined);
    api<typeof review>("/api/billing/needs-review").then(setReview).catch(() => undefined);
    api<Sched>("/api/billing/schedules").then(setSched).catch(() => undefined);
    api<AP[]>("/api/billing/autopay").then(setAutos).catch(() => undefined);
  };
  useEffect(() => { load(); }, [filter]);
  useEffect(() => { api<Kid[]>("/api/children").then(setKids).catch(() => undefined); }, []);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setError(""); setNote("");
    try { await fn(); setNote(ok); load(); } catch (e) { setError((e as Error).message); }
  };
  const show = async (id: number) => setOpen(await api<Detail>(`/api/billing/invoices/${id}`));
  const refresh = async (d: Detail) => { setOpen(await api<Detail>(`/api/billing/invoices/${d.id}`)); load(); };
  const run = (d: Detail, fn: () => Promise<unknown>, ok: string) => act(async () => { await fn(); await refresh(d); }, ok);

  return (
    <section aria-label="Billing">
      <h1>Billing</h1>
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      {sum && (
        <>
          <p>Owed by families: <strong>{usd(sum.family_outstanding)}</strong> ({usd(sum.family_overdue)} past due) · Expected from the state: <strong>{usd(sum.state_outstanding)}</strong> · Collected in the last 30 days: <strong>{usd(sum.collected_30_days)}</strong></p>
          <p><small>Online payments: {sum.payments_provider === "stripe" ? "Stripe (test mode until the director approves live mode)" : "practice mode, no real money moves"}.</small></p>
        </>
      )}
      {review.length > 0 && (
        <div aria-label="Payments to check">
          <h2>Payments to check</h2>
          <ul>{review.map((r) => <li key={r.id}>{usd(r.amount_cents)} on invoice {r.invoice_number ?? "(none)"} arrived after the invoice was paid, closed or cancelled. <button onClick={() => act(() => api(`/api/billing/payments/${r.id}/clear-review`, "POST"), "Marked as checked.")} aria-label={`Mark payment ${r.id} checked`}>Mark checked</button></li>)}</ul>
        </div>
      )}
      <h2>Make invoices</h2>
      <p>
        <label>Bill <select value={freq} onChange={(e) => setFreq(e.target.value)}><option value="weekly">Weekly (starts on a Monday)</option><option value="monthly">Monthly (starts on the 1st)</option></select></label>{" "}
        <label>Period starts <input type="date" value={period} onChange={(e) => setPeriod(e.target.value)} /></label>{" "}
        <button onClick={() => act(async () => { const r = await api<{ created: number[]; skipped: { child: string; reason: string }[] }>("/api/billing/generate", "POST", { period_start: period, frequency: freq }); setNote(`${r.created.length} draft invoice(s) made. ${r.skipped.length ? "Skipped: " + r.skipped.map((s) => `${s.child} (${s.reason})`).join("; ") : ""}`); }, "")}>Make draft invoices</button>{" "}
        <button onClick={() => act(async () => { const r = await api<{ issued: number }>("/api/billing/issue-all", "POST"); setNote(`${r.issued} invoice(s) issued.`); }, "")}>Issue all drafts</button>
      </p>
      <details>
        <summary>Weekly or monthly billing for each child{sched ? ` (usual: ${sched.default})` : ""}</summary>
        <table aria-label="Billing schedule for each child">
          <thead><tr><th>Child</th><th>Billed</th></tr></thead>
          <tbody>{sched?.children.map((c) => (
            <tr key={c.id}><td>{c.name}</td><td>
              <select aria-label={`Billing schedule for ${c.name}`} value={c.frequency ?? ""} onChange={(e) => act(() => api(`/api/billing/children/${c.id}/frequency`, "PUT", { frequency: e.target.value || null }), `Saved for ${c.name}.`)}>
                <option value="">Usual ({sched.default})</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>
              </select></td></tr>
          ))}</tbody>
        </table>
      </details>
      <details>
        <summary>Families on auto-pay ({autos.length})</summary>
        {autos.length === 0 ? <p>No family has auto-pay on.</p> : (
          <ul>{autos.map((a) => (
            <li key={a.guardian_id}>{a.guardian}: {a.brand} ending {a.last4}{" "}
              <button onClick={() => { const v = window.prompt(`Why are you turning off auto-pay for ${a.guardian}?`); if (v) act(() => api(`/api/billing/autopay/${a.guardian_id}/cancel`, "POST", { reason: v }), `Auto-pay is off for ${a.guardian}.`); }} aria-label={`Turn off auto-pay for ${a.guardian}`}>Turn off</button></li>
          ))}</ul>
        )}
      </details>
      <details>
        <summary>Add a one-off fee or charge</summary>
        <p>
          <label>Child <select value={fee.child_id} onChange={(e) => setFee({ ...fee, child_id: e.target.value })}><option value="">Choose</option>{kids.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}</select></label>{" "}
          <label>What for <input value={fee.description} onChange={(e) => setFee({ ...fee, description: e.target.value })} /></label>{" "}
          <label>Amount ($) <input inputMode="decimal" value={fee.amount} onChange={(e) => setFee({ ...fee, amount: e.target.value })} /></label>{" "}
          <button onClick={() => act(async () => { await api("/api/billing/invoices", "POST", { child_id: Number(fee.child_id), lines: [{ description: fee.description, amount_cents: cents(fee.amount) }] }); setFee({ child_id: "", description: "", amount: "" }); }, "Draft invoice made.")}>Make draft</button>
        </p>
      </details>
      <h2>Invoices</h2>
      <p><label>Show <select value={filter} onChange={(e) => setFilter(e.target.value)}><option value="">All</option>{["draft", "open", "partial", "overdue", "paid", "void"].map((s) => <option key={s} value={s}>{SAY[s]}</option>)}</select></label></p>
      <table aria-label="Invoices">
        <thead><tr><th>Invoice</th><th>Child</th><th>Billed to</th><th>Status</th><th>Due</th><th>Family owes</th><th>State expected</th><th></th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id}><td>{r.number ?? "Draft"}</td><td>{r.child}</td><td>{r.billed_to}</td><td>{SAY[r.status] ?? r.status}</td><td>{day(r.due_date)}</td><td>{usd(r.family_balance)}</td><td>{usd(r.state_outstanding)}</td>
            <td><button onClick={() => show(r.id)} aria-label={`Open invoice ${r.number ?? "draft"} for ${r.child}`}>Open</button></td></tr>
        ))}</tbody>
      </table>
      {rows.length === 0 && <p>No invoices yet.</p>}
      {open && (
        <section aria-label={`Invoice ${open.number ?? "draft"}`}>
          <h2>{open.number ?? "Draft invoice"} for {open.child}</h2>
          <p>Billed to {open.billed_to} · due {day(open.due_date)} · {SAY[open.status] ?? open.status}</p>
          <table aria-label="Invoice lines">
            <thead><tr><th>Line</th><th>Who pays</th><th>Amount</th><th></th></tr></thead>
            <tbody>{open.lines.map((l) => <tr key={l.id}><td>{l.description}</td><td>{l.payer === "state" ? "State" : "Family"}</td><td>{usd(l.amount_cents)}</td>
              <td>{open.raw_status === "draft" && <button onClick={() => run(open, () => api(`/api/billing/invoices/${open.id}/lines/${l.id}`, "DELETE"), "Line removed.")} aria-label={`Remove line ${l.description}`}>Remove</button>}</td></tr>)}</tbody>
          </table>
          {open.raw_status === "draft" && (
            <p>
              <label>New line <input value={line.description} onChange={(e) => setLine({ ...line, description: e.target.value })} /></label>{" "}
              <label>Amount ($, minus for a credit) <input inputMode="decimal" value={line.amount} onChange={(e) => setLine({ ...line, amount: e.target.value })} /></label>{" "}
              <button onClick={() => run(open, () => api(`/api/billing/invoices/${open.id}/lines`, "POST", { description: line.description, amount_cents: cents(line.amount), payer: line.payer }), "Line added.")}>Add line</button>{" "}
              <button onClick={() => run(open, () => api(`/api/billing/invoices/${open.id}/issue`, "POST"), "Invoice issued. The family was emailed if their email is approved.")}>Issue invoice</button>
            </p>
          )}
          {open.payments.length > 0 && (
            <table aria-label="Payments on this invoice">
              <thead><tr><th>Date</th><th>Type</th><th>Method</th><th>Amount</th><th></th></tr></thead>
              <tbody>{open.payments.map((p) => (
                <tr key={p.id}><td>{day(p.received_on)}</td><td>{p.kind === "refund" ? "Refund" : p.payer === "state" ? "State payment" : "Payment"}{p.voided ? " (voided)" : ""}</td><td>{p.method}{p.online ? " (online)" : ""}</td><td>{usd(p.amount_cents)}</td>
                  <td>{!p.voided && p.kind === "payment" && (p.online
                    ? p.payer === "family" && <button onClick={() => { const v = window.prompt("Refund how many dollars?", String(p.amount_cents / 100)); if (v) run(open, () => api(`/api/billing/payments/${p.id}/refund`, "POST", { amount_cents: cents(v) }), "Refund sent."); }} aria-label={`Refund payment ${p.id}`}>Refund</button>
                    : <button onClick={() => { const v = window.prompt("Why is this payment being voided?"); if (v) run(open, () => api(`/api/billing/payments/${p.id}/void`, "POST", { reason: v }), "Payment voided."); }} aria-label={`Void payment ${p.id}`}>Void</button>)}</td></tr>
              ))}</tbody>
            </table>
          )}
          {open.autopay_attempts.length > 0 && <p><small>Auto-pay: {open.autopay_attempts.map((a) => `${day(a.on)} ${a.status}${a.error ? ` (${a.error})` : ""}`).join("; ")}</small></p>}
          {open.raw_status === "open" && (
            <>
              <p>
                <label>Payment received ($) <input inputMode="decimal" value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} /></label>{" "}
                <label>From <select value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}><option value="check">Check</option><option value="cash">Cash</option><option value="state">State (Child Care Assistance)</option><option value="other">Other</option></select></label>{" "}
                <label>Check or reference no. <input value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} /></label>{" "}
                <button onClick={() => run(open, async () => { await api(`/api/billing/invoices/${open.id}/payments`, "POST", { amount_cents: cents(pay.amount), method: pay.method, reference: pay.reference || null }); setPay({ amount: "", method: pay.method, reference: "" }); }, "Payment recorded.")}>Record payment</button>
              </p>
              {open.payments.every((p) => p.voided) && <button onClick={() => { const v = window.prompt("Why is this invoice being cancelled?"); if (v) run(open, () => api(`/api/billing/invoices/${open.id}/void`, "POST", { reason: v }), "Invoice cancelled."); }}>Cancel invoice</button>}
            </>
          )}
          <p><button onClick={() => setOpen(null)}>Close invoice</button></p>
        </section>
      )}
    </section>
  );
}
