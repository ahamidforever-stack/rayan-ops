import { FormEvent, useEffect, useState } from "react";
import InstallHelp from "./Install";
import Notifications from "./Notifications";
import { AbsenceForm, Calendar, Documents, PickupRequests } from "./FamilyTools";
import { api, User } from "./api";

type Today = { status: "not_here_yet" | "here" | "picked_up" | "absent"; checked_in_at: string | null; checked_out_at: string | null; picked_up_by: string | null };
type Me = { guardian: { id: number; name: string }; checkin_enabled: boolean; children: { id: number; name: string; can_pickup: boolean; unread_messages: number; photo_consent: boolean; today: Today }[] };
type Update = { day: string; summary: string | null; photos: { id: number; caption: string | null }[]; entries: { at: string; kind: string; detail: string | null; minutes: number | null }[] };
type Inc = { id: number; occurred_at: string; location: string | null; category: string; severity: string; description: string; action_taken: string | null; medical_attention: boolean; acknowledged: boolean };
type Agr = { id: number; title: string; status: string; expires_at: string | null; my_status: string; body?: string; disclosure?: string; signers: { id: number; name: string; status: string; typed_name: string | null; signed_at: string | null }[] };
type Msg = { id: number; from_parent: boolean; sender: string; body: string; created_at: string };
type Hist = { day: string; status: string; checked_in_at: string | null; checked_out_at: string | null; dropped_off_by: string | null; picked_up_by: string | null };
type Health = Record<string, string | boolean | null | undefined> & { needs_review?: boolean };

const time = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "");
const LABEL: Record<Today["status"], string> = { not_here_yet: "Not here yet", here: "Here now", picked_up: "Picked up", absent: "Absent today" };
const FIELDS: [string, string][] = [
  ["allergies", "Allergies"], ["medications", "Medications"], ["conditions", "Medical conditions"], ["dietary", "Diet"],
  ["special_instructions", "Anything the teachers should know"], ["physician_name", "Doctor"], ["physician_phone", "Doctor's phone"],
];

function HealthForm({ childId, name }: { childId: number; name: string }) {
  const [form, setForm] = useState<Record<string, string>>({});
  const [physical, setPhysical] = useState("");
  const [review, setReview] = useState(false);
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  useEffect(() => {
    api<Health>(`/api/parent/children/${childId}/health`).then((r) => {
      setForm(Object.fromEntries(FIELDS.map(([k]) => [k, String(r[k] ?? "")])));
      setPhysical(String(r.physical_date ?? "")); setReview(!!r.needs_review);
    }).catch((e) => setError((e as Error).message));
  }, [childId]);
  async function save(e: FormEvent) {
    e.preventDefault(); setError(""); setNote("");
    try { await api(`/api/parent/children/${childId}/health`, "PUT", { ...form, physical_date: physical || null }); setNote("Saved. The office will check it."); setReview(true); }
    catch (err) { setError((err as Error).message); }
  }
  return (
    <form onSubmit={save} aria-label={`Health information for ${name}`}>
      {review && <p><small>Waiting for the office to check your last update.</small></p>}
      {FIELDS.map(([k, lbl]) => (
        <div key={k}><label>{lbl}<br /><input style={{ width: "100%" }} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label></div>
      ))}
      <div><label>Date of last physical<br /><input type="date" value={physical} onChange={(e) => setPhysical(e.target.value)} /></label></div>
      <button>Save health information</button>
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
    </form>
  );
}

function Updates({ childId, name }: { childId: number; name: string }) {
  const [rows, setRows] = useState<Update[] | null>(null);
  useEffect(() => { api<Update[]>(`/api/parent/children/${childId}/updates`).then(setRows); }, [childId]);
  if (!rows) return <p>Loading...</p>;
  if (rows.length === 0) return <p>No daily updates for {name} yet.</p>;
  return (
    <div aria-label={`Daily updates for ${name}`}>
      {rows.map((r) => (
        <article key={r.day}>
          <h3>{new Date(r.day + "T12:00:00").toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}</h3>
          {r.summary && <p>{r.summary}</p>}
          {r.photos.map((p) => <img key={p.id} src={`/api/parent/children/${childId}/photos/${p.id}`} alt={p.caption ?? `Photo of ${name}`} style={{ maxWidth: "100%", height: 180, margin: 4 }} />)}
          <ul>{r.entries.map((e, i) => <li key={i}>{time(e.at)} · {e.kind}{e.minutes ? ` ${e.minutes} min` : ""}{e.detail ? `: ${e.detail}` : ""}</li>)}</ul>
        </article>
      ))}
    </div>
  );
}

type News = { id: number; title: string; body: string; created_at: string; audience: string; photos: number[] };

function Announcements() {
  const [rows, setRows] = useState<News[] | null>(null);
  useEffect(() => { api<News[]>("/api/parent/announcements").then(setRows).catch(() => setRows([])); }, []);
  if (!rows || rows.length === 0) return null;
  return (
    <section aria-label="News from the center">
      <h2>News from the center</h2>
      {rows.slice(0, 5).map((n) => (
        <article key={n.id}>
          <h3>{n.title}</h3>
          <p><small>{new Date(n.created_at).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}{n.audience !== "Everyone" ? ` · ${n.audience}` : ""}</small></p>
          <p>{n.body}</p>
          {n.photos.map((p) => <img key={p} src={`/api/parent/announcements/photos/${p}`} alt={`Photo for ${n.title}`} style={{ maxWidth: "100%", height: 180, margin: 4 }} />)}
        </article>
      ))}
    </section>
  );
}

const AGR_SAY: Record<string, string> = { sent: "Waiting for your signature", signed: "Signed by you, waiting for the center", executed: "Complete", declined: "Declined", void: "Cancelled", expired: "Expired" };

function Agreements({ childId, name }: { childId: number; name: string }) {
  const [rows, setRows] = useState<Agr[] | null>(null);
  const [open, setOpen] = useState<Agr | null>(null);
  const [typed, setTyped] = useState(""); const [agree, setAgree] = useState(false); const [consent, setConsent] = useState(false); const [pw, setPw] = useState("");
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  const base = `/api/parent/children/${childId}/contracts`;
  const load = () => api<Agr[]>(base).then(setRows);
  useEffect(() => { load(); }, [childId]);
  async function show(id: number) { setOpen(await api<Agr>(`${base}/${id}`)); setTyped(""); setAgree(false); setConsent(false); setPw(""); setError(""); setNote(""); }
  async function sign() {
    if (!open) return;
    setError(""); setNote("");
    if (!consent) { setError("Please agree to use electronic records and signatures."); return; }
    if (!agree) { setError("Tick the box to say you agree to this agreement."); return; }
    if (typed.trim().length < 3) { setError("Type your full name."); return; }
    if (!pw) { setError("Enter your password to confirm."); return; }
    try { await api(`${base}/${open.id}/sign`, "POST", { typed_name: typed, agree, consent_electronic: consent, password: pw }); setNote("Thank you. Your signature is saved."); setPw(""); await show(open.id); setNote("Thank you. Your signature is saved."); load(); }
    catch (e) { setError((e as Error).message); }
  }
  async function decline() {
    const reason = window.prompt("Please tell us why you are not signing, so the office can help.");
    if (!reason || !open) return;
    try { await api(`${base}/${open.id}/decline`, "POST", { reason }); setOpen(null); load(); } catch (e) { setError((e as Error).message); }
  }
  if (!rows) return <p>Loading...</p>;
  if (rows.length === 0) return <p>No agreements to sign for {name}.</p>;
  return (
    <div aria-label={`Agreements for ${name}`}>
      <ul>{rows.map((r) => <li key={r.id}><strong>{r.title}</strong>: {AGR_SAY[r.status] ?? r.status} <button onClick={() => show(r.id)} aria-label={`Open ${r.title}`}>Open</button></li>)}</ul>
      {open && (
        <section aria-label={open.title}>
          <h3>{open.title}</h3>
          <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit" }}>{open.body}</pre>
          {open.status === "sent" && open.my_status === "pending" ? (
            <div className="panel">
              <p><small>{open.disclosure}</small></p>
              <label><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> I agree to use electronic records and signatures</label><br />
              <label><input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> I have read this agreement and I agree to it</label><br />
              <label>Type your full name <input value={typed} onChange={(e) => setTyped(e.target.value)} /></label>{" "}
              <label>Your password <input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" /></label>{" "}
              <button onClick={sign}>Sign agreement</button> <button onClick={decline}>I do not want to sign</button>
            </div>
          ) : <p><strong>{AGR_SAY[open.status] ?? open.status}</strong></p>}
          {["signed", "executed"].includes(open.status) && <p><a href={`${base}/${open.id}/pdf`}>Download your copy (PDF)</a></p>}
          <ul>{open.signers.map((s) => <li key={s.id}>{s.name}: {s.status}{s.signed_at ? `, ${new Date(s.signed_at).toLocaleDateString()}` : ""}</li>)}</ul>
        </section>
      )}
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
    </div>
  );
}

function Incidents({ childId, name }: { childId: number; name: string }) {
  const [rows, setRows] = useState<Inc[] | null>(null);
  const [error, setError] = useState("");
  const load = () => api<Inc[]>(`/api/parent/children/${childId}/incidents`).then(setRows);
  useEffect(() => { load(); }, [childId]);
  async function ack(id: number) {
    try { await api(`/api/parent/children/${childId}/incidents/${id}/acknowledge`, "POST"); load(); } catch (e) { setError((e as Error).message); }
  }
  if (!rows) return <p>Loading...</p>;
  if (rows.length === 0) return <p>No incident reports for {name}.</p>;
  return (
    <div aria-label={`Incident reports for ${name}`}>
      {rows.map((r) => (
        <article key={r.id}>
          <h3>{new Date(r.occurred_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}: {r.category}</h3>
          <p>{r.description}</p>
          {r.action_taken && <p><strong>What we did:</strong> {r.action_taken}</p>}
          {r.acknowledged ? <p><small>You confirmed you have read this.</small></p> : <button onClick={() => ack(r.id)}>I have read this report</button>}
        </article>
      ))}
      <p className="error" role="alert">{error}</p>
    </div>
  );
}

function Messages({ childId, name, onRead }: { childId: number; name: string; onRead: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [body, setBody] = useState(""); const [error, setError] = useState("");
  const load = () => api<Msg[]>(`/api/parent/children/${childId}/messages`).then((m) => { setMsgs(m); onRead(); });
  useEffect(() => { load(); }, [childId]);
  async function send() {
    setError("");
    try { await api(`/api/parent/children/${childId}/messages`, "POST", { body }); setBody(""); load(); } catch (e) { setError((e as Error).message); }
  }
  return (
    <div aria-label={`Messages about ${name}`}>
      {msgs.length === 0 && <p>No messages yet. Write to {name}'s teachers below.</p>}
      <ul>{msgs.map((m) => <li key={m.id}><strong>{m.from_parent ? "You" : m.sender}</strong> <small>{time(m.created_at)}</small><br />{m.body}</li>)}</ul>
      <textarea aria-label="Your message" rows={3} style={{ width: "100%" }} value={body} onChange={(e) => setBody(e.target.value)} />
      <button onClick={send} disabled={!body.trim()}>Send message</button>
      <p className="error" role="alert">{error}</p>
    </div>
  );
}

type Inv = { id: number; number: string; child: string; status: string; period_start: string | null; period_end: string | null; due_date: string; family_total: number; family_paid: number; family_balance: number; lines?: { description: string; amount_cents: number; payer: string }[]; payments?: { amount_cents: number; kind: string; method: string; received_on: string }[] };
type Auto = { turned_off_by_center?: boolean; available: boolean; enabled: boolean; brand: string | null; last4: string | null; exp_month: number | null; exp_year: number | null; consent_text: string };
const usd = (c: number) => `${c < 0 ? "-" : ""}$${(Math.abs(c) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const dueDay = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
const INV_SAY: Record<string, string> = { open: "Due", partial: "Partly paid", overdue: "Past due", paid: "Paid" };

function Invoices({ onNote }: { onNote: (m: string) => void }) {
  const [rows, setRows] = useState<Inv[] | null>(null);
  const [auto, setAuto] = useState<Auto | null>(null);
  const [open, setOpen] = useState<Inv | null>(null);
  const [agree, setAgree] = useState(false);
  const [showSetup, setShowSetup] = useState(false);
  const [error, setError] = useState("");
  const load = () => {
    api<Inv[]>("/api/parent/invoices").then(setRows).catch((e) => setError((e as Error).message));
    api<Auto>("/api/parent/autopay").then(setAuto).catch(() => undefined);
  };
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const sid = q.get("session_id"); const result = q.get("pay");
    if (result) window.history.replaceState({}, "", "/");
    if (result === "done" && sid) {
      api<{ result: string }>(`/api/parent/checkout/${encodeURIComponent(sid)}/sync`, "POST")
        .then((r) => onNote(r.result === "not finished" ? "Your payment is still being confirmed. It will show here shortly." : "Thank you. Your payment was received."))
        .catch((e) => setError((e as Error).message)).finally(load);
    } else {
      if (result === "cancelled") onNote("No payment was made.");
      load();
    }
  }, []);
  async function go(path: string, body?: unknown) {
    setError("");
    try { const r = await api<{ url: string }>(path, "POST", body); window.location.href = r.url; } catch (e) { setError((e as Error).message); }
  }
  async function show(id: number) { setOpen(await api<Inv>(`/api/parent/invoices/${id}`)); }
  async function off() {
    setError("");
    try { setAuto(await api<Auto>("/api/parent/autopay/off", "POST")); onNote("Auto-pay is off. Nothing more will be charged automatically."); } catch (e) { setError((e as Error).message); }
  }
  if (!rows) return <p>Loading...</p>;
  return (
    <section aria-label="Invoices and payments">
      <h2>Invoices and payments</h2>
      <p className="error" role="alert">{error}</p>
      {rows.length === 0 && <p>You have no invoices right now.</p>}
      {rows.length > 0 && (
        <table aria-label="Your invoices">
          <thead><tr><th>Invoice</th><th>Child</th><th>Status</th><th>Due</th><th>You owe</th><th></th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}>
              <td>{r.number}</td><td>{r.child}</td><td>{INV_SAY[r.status] ?? r.status}</td><td>{dueDay(r.due_date)}</td><td>{usd(r.family_balance)}</td>
              <td>
                <button onClick={() => show(r.id)} aria-label={`Details for invoice ${r.number}`}>Details</button>{" "}
                {r.family_balance > 0 && auto?.available && <button onClick={() => go(`/api/parent/invoices/${r.id}/pay`)} aria-label={`Pay ${usd(r.family_balance)} for invoice ${r.number}`}>Pay {usd(r.family_balance)}</button>}
              </td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {rows.length > 0 && !auto?.available && <p><small>To pay, please see the front desk. Online payment is not turned on yet.</small></p>}
      {open && (
        <div aria-label={`Invoice ${open.number}`}>
          <h3>Invoice {open.number}</h3>
          <ul>{open.lines?.filter((l) => l.payer === "family").map((l, i) => <li key={i}>{l.description}: {usd(l.amount_cents)}</li>)}</ul>
          {open.lines?.some((l) => l.payer === "state") && <p><small>The state's Child Care Assistance covers its part separately. You are only asked to pay the amounts above.</small></p>}
          {open.payments && open.payments.length > 0 && <ul>{open.payments.map((p, i) => <li key={i}>{p.kind === "refund" ? "Refund" : "Payment"} {usd(p.amount_cents)} on {dueDay(p.received_on)}</li>)}</ul>}
          <button onClick={() => setOpen(null)}>Close details</button>
        </div>
      )}
      {auto?.available && (
        <div aria-label="Auto-pay">
          <h3>Auto-pay</h3>
          {auto.enabled ? (
            <>
              <p>Auto-pay is on, using {auto.brand} ending in {auto.last4}. Each invoice is charged on its due date.</p>
              <button onClick={off}>Turn off auto-pay</button>
            </>
          ) : (
            <>
              <p>Auto-pay is off.</p>
              {auto.turned_off_by_center && <p><small>The center turned auto-pay off. Please see the front desk if you have questions.</small></p>}
              {!showSetup && <button onClick={() => setShowSetup(true)}>Set up auto-pay</button>}
              {showSetup && (
                <>
                  <p>{auto.consent_text}</p>
                  <p><label><input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> I agree to auto-pay as described above</label></p>
                  <button onClick={() => go("/api/parent/autopay/setup", { agree })}>Continue to the secure payment page</button>
                </>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}

export default function Portal({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState(""); const [note, setNote] = useState("");
  const [open, setOpen] = useState<{ id: number; what: "history" | "health" | "updates" | "messages" | "incidents" | "agreements" | "absence" | "pickup" | "docs" } | null>(null);
  const [hist, setHist] = useState<Hist[]>([]);
  const [tab, setTab] = useState<"today" | "messages" | "pay" | "more">(new URLSearchParams(window.location.search).has("pay") ? "pay" : "today");
  useEffect(() => {
    const go = (t: string) => { if (t === "today" || t === "messages" || t === "pay" || t === "more") setTab(t); };
    const q = new URLSearchParams(window.location.search).get("tab"); if (q) go(q);
    const onMsg = (e: MessageEvent) => { if (e.data && typeof e.data.openTab === "string") go(e.data.openTab); };
    navigator.serviceWorker?.addEventListener("message", onMsg);
    return () => navigator.serviceWorker?.removeEventListener("message", onMsg);
  }, []);
  const unread = me ? me.children.reduce((n, c) => n + c.unread_messages, 0) : 0;
  const load = () => api<Me>("/api/parent/me").then(setMe).catch((e) => setError((e as Error).message));
  useEffect(() => { load(); }, []);
  async function act(id: number, what: "check-in" | "check-out", name: string) {
    setError(""); setNote("");
    try { await api(`/api/parent/children/${id}/${what}`, "POST"); setNote(what === "check-in" ? `${name} is checked in.` : `${name} is checked out.`); load(); }
    catch (e) { setError((e as Error).message); }
  }
  async function showHistory(id: number) {
    setOpen({ id, what: "history" });
    setHist(await api<Hist[]>(`/api/parent/children/${id}/attendance`));
  }
  return (
    <>
      <header className="appbar"><strong>Rayan Academy</strong><span>{user.name}</span></header>
      <main className="portal">
        <h1>{tab === "pay" ? "Pay" : tab === "messages" ? "Messages" : tab === "more" ? "More" : `Welcome${me ? `, ${me.guardian.name}` : ""}`}</h1>
        <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
        {tab === "pay" && me && <Invoices onNote={setNote} />}
        {tab === "messages" && me && (me.children.length === 0 ? <p>No children are linked to your account yet.</p> : me.children.map((c) => (
          <section key={c.id} aria-label={`Messages for ${c.name}`}>
            <h2>{c.name}</h2>
            <p><small>Your message goes to {c.name}'s teachers. The director can also see conversations. For anything urgent, please call the front desk.</small></p>
            <Messages childId={c.id} name={c.name} onRead={load} />
          </section>
        )))}
        {tab === "more" && (
          <>
            <Calendar />
            <Notifications />
            <InstallHelp />
            <section aria-label="Account"><h2>Your account</h2><p>Signed in as {user.name}.</p><button onClick={onLogout}>Sign out</button></section>
          </>
        )}
        {tab === "today" && me && <Announcements />}
        {tab === "today" && me && me.children.length === 0 && <p>No children are linked to your account yet. Please ask the front desk.</p>}
        {tab === "today" && me?.children.map((c) => (
          <section key={c.id} aria-label={c.name}>
            <h2>{c.name}</h2>
            <p><strong>{LABEL[c.today.status]}</strong>
              {c.today.checked_in_at && <> · in at {time(c.today.checked_in_at)}</>}
              {c.today.checked_out_at && <> · out at {time(c.today.checked_out_at)}{c.today.picked_up_by ? ` with ${c.today.picked_up_by}` : ""}</>}</p>
            {me.checkin_enabled && (c.today.status === "not_here_yet" || c.today.status === "picked_up" || c.today.status === "absent") && <button onClick={() => act(c.id, "check-in", c.name)}>Check {c.name} in</button>}
            {me.checkin_enabled && c.today.status === "here" && c.can_pickup && <button onClick={() => act(c.id, "check-out", c.name)}>Check {c.name} out</button>}
            {!me.checkin_enabled && <p><small>Please check in and out at the front desk.</small></p>}
            <p>
              <button onClick={() => showHistory(c.id)}>Recent days for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "updates" })}>Daily updates for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "messages" })}>Messages about {c.name}{c.unread_messages ? ` (${c.unread_messages} new)` : ""}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "incidents" })}>Incident reports for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "agreements" })}>Agreements for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "health" })}>Health information for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "absence" })}>{c.name} will be away</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "pickup" })}>Someone else picks up {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "docs" })}>Send a record for {c.name}</button>
            </p>
            {open?.id === c.id && open.what === "history" && (
              hist.length === 0 ? <p>No visits in the last two weeks.</p> : (
                <table aria-label={`Recent days for ${c.name}`}>
                  <thead><tr><th>Day</th><th>Status</th><th>In</th><th>Out</th></tr></thead>
                  <tbody>{hist.map((h, i) => <tr key={i}><td>{h.day}</td><td>{h.status === "absent" ? "Absent" : "Present"}</td><td>{time(h.checked_in_at)} {h.dropped_off_by && <small>{h.dropped_off_by}</small>}</td><td>{time(h.checked_out_at)} {h.picked_up_by && <small>{h.picked_up_by}</small>}</td></tr>)}</tbody>
                </table>
              )
            )}
            {open?.id === c.id && open.what === "updates" && (
              <>
                <p><label><input type="checkbox" checked={c.photo_consent} onChange={async (e) => { try { await api(`/api/parent/children/${c.id}/photo-consent`, "PUT", { photo_consent: e.target.checked }); load(); } catch (err) { setError((err as Error).message); } }} /> Teachers may add photos of {c.name} to daily updates</label></p>
                <Updates childId={c.id} name={c.name} />
              </>
            )}
            {open?.id === c.id && open.what === "agreements" && <Agreements childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "incidents" && <Incidents childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "messages" && <Messages childId={c.id} name={c.name} onRead={load} />}
            {open?.id === c.id && open.what === "health" && <HealthForm childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "absence" && <AbsenceForm childId={c.id} name={c.name} onChange={load} />}
            {open?.id === c.id && open.what === "pickup" && <PickupRequests childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "docs" && <Documents childId={c.id} name={c.name} />}
          </section>
        ))}
      </main>
      <nav className="tabbar" aria-label="Main">
        {([["today", "Today"], ["messages", unread ? `Messages (${unread})` : "Messages"], ["pay", "Pay"], ["more", "More"]] as const).map(([k, label]) => (
          <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => { setTab(k); setNote(""); setError(""); window.scrollTo(0, 0); }}>{label}</button>
        ))}
      </nav>
    </>
  );
}
