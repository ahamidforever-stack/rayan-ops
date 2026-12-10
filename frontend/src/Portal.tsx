import { FormEvent, useEffect, useState } from "react";
import InstallHelp from "./Install";
import Notifications from "./Notifications";
import { AbsenceForm, Calendar, CloseAccount, Documents, PickupRequests } from "./FamilyTools";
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
      {(() => {
        const past = rows.filter((r) => r.status === "overdue"); const cur = rows.filter((r) => r.status === "open" || r.status === "partial");
        const sum = (l: Inv[]) => l.reduce((n, r) => n + r.family_balance, 0);
        return (
          <dl className="paysummary" aria-label="Balance summary">
            <div><dt>Total due</dt><dd><strong>{usd(sum(past) + sum(cur))}</strong></dd></div>
            <div><dt>{past.length} past due {past.length === 1 ? "invoice" : "invoices"}</dt><dd>{usd(sum(past))}</dd></div>
            <div><dt>{cur.length} current {cur.length === 1 ? "invoice" : "invoices"}</dt><dd>{usd(sum(cur))}</dd></div>
          </dl>
        );
      })()}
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

const initials = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
type Thread = { id: number; name: string; last: Msg | null };

/** One list of conversations, newest first, with an unread dot. */
function Inbox({ kids, onOpen }: { kids: Me["children"]; onOpen: (id: number) => void }) {
  const [rows, setRows] = useState<Thread[] | null>(null);
  useEffect(() => {
    Promise.all(kids.map(async (c) => {
      const m = await api<Msg[]>(`/api/parent/children/${c.id}/messages`).catch(() => [] as Msg[]);
      return { id: c.id, name: c.name, last: m.length ? m[m.length - 1] : null };
    })).then(setRows);
  }, [kids.map((k) => `${k.id}:${k.unread_messages}`).join(",")]);
  if (!rows) return <p>Loading...</p>;
  const sorted = [...rows].sort((a, b) => (b.last?.created_at ?? "").localeCompare(a.last?.created_at ?? ""));
  return (
    <ul className="childlist" aria-label="Conversations">
      {sorted.map((t) => {
        const unread = kids.find((k) => k.id === t.id)?.unread_messages ?? 0;
        return (
          <li key={t.id}>
            <button className="childrow" onClick={() => onOpen(t.id)}>
              <span className="avatar" aria-hidden="true">{initials(t.name)}</span>
              <span className="grow"><strong>About {t.name}</strong><br /><small>{t.last ? `${t.last.from_parent ? "You" : t.last.sender}: ${t.last.body}`.slice(0, 80) : "No messages yet. Tap to write to the teachers."}</small></span>
              {unread > 0 && <span className="badge" aria-label={`${unread} unread`}>{unread}</span>}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function ParentSettings() {
  const [on, setOn] = useState<boolean | null>(null); const [note, setNote] = useState(""); const [error, setError] = useState("");
  useEffect(() => { api<{ daily_report_email: boolean }>("/api/parent/preferences").then((r) => setOn(r.daily_report_email)).catch((e) => setError((e as Error).message)); }, []);
  async function change(v: boolean) {
    setError(""); setNote("");
    try { const r = await api<{ daily_report_email: boolean }>("/api/parent/preferences", "PUT", { daily_report_email: v }); setOn(r.daily_report_email); setNote(v ? "Daily report emails are on." : "Daily report emails are off. You can still read reports in the app."); }
    catch (e) { setError((e as Error).message); }
  }
  return (
    <section aria-label="Settings">
      <h2>Settings</h2>
      {on !== null && <p><label><input type="checkbox" checked={on} onChange={(e) => change(e.target.checked)} /> Email me the daily report</label></p>}
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
    </section>
  );
}

type TabKey = "today" | "messages" | "pay" | "paperwork" | "more";
const TABS: TabKey[] = ["today", "messages", "pay", "paperwork", "more"];

export default function Portal({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState(""); const [note, setNote] = useState("");
  const [open, setOpen] = useState<{ id: number; what: "history" | "health" | "updates" | "incidents" | "agreements" | "absence" | "pickup" | "docs" } | null>(null);
  const [kid, setKid] = useState<number | null>(null);
  const [thread, setThread] = useState<number | null>(null);
  const [hist, setHist] = useState<Hist[]>([]);
  const [tab, setTab] = useState<TabKey>(new URLSearchParams(window.location.search).has("pay") ? "pay" : "today");
  useEffect(() => {
    const go = (t: string) => { if ((TABS as string[]).includes(t)) setTab(t as TabKey); };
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
  const goTab = (k: TabKey) => { setTab(k); setNote(""); setError(""); setOpen(null); setKid(null); setThread(null); window.scrollTo(0, 0); };
  const child = me?.children.find((c) => c.id === kid) ?? null;
  const threadKid = me?.children.find((c) => c.id === thread) ?? null;
  const title = tab === "pay" ? "Payments" : tab === "messages" ? "Messages" : tab === "more" ? "More" : tab === "paperwork" ? "Paperwork" : child ? child.name : `Welcome${me ? `, ${me.guardian.name}` : ""}`;
  const needsAction = me?.checkin_enabled ? me.children.filter((c) => (c.today.status === "here" && c.can_pickup) || c.today.status === "not_here_yet" || c.today.status === "picked_up" || c.today.status === "absent") : [];
  return (
    <>
      <header className="appbar"><strong>Rayan Academy</strong><span>{user.name}</span></header>
      <main className="portal">
        <h1>{title}</h1>
        <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
        {tab === "pay" && me && <Invoices onNote={setNote} />}
        {tab === "messages" && me && (me.children.length === 0 ? <p>No children are linked to your account yet.</p> : threadKid ? (
          <section aria-label={`Messages for ${threadKid.name}`}>
            <p><button onClick={() => setThread(null)}>All conversations</button></p>
            <h2>About {threadKid.name}</h2>
            <p><small>Your message goes to {threadKid.name}'s teachers. The director can also see conversations. For anything urgent, please call the front desk.</small></p>
            <Messages childId={threadKid.id} name={threadKid.name} onRead={load} />
          </section>
        ) : <Inbox kids={me.children} onOpen={setThread} />)}
        {tab === "paperwork" && me && (me.children.length === 0 ? <p>No children are linked to your account yet.</p> : me.children.map((c) => (
          <section key={c.id} aria-label={`Paperwork for ${c.name}`}>
            <h2>{c.name}</h2>
            <p>
              <button onClick={() => setOpen({ id: c.id, what: "agreements" })}>Agreements for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "health" })}>Health information for {c.name}</button>{" "}
              <button onClick={() => setOpen({ id: c.id, what: "docs" })}>Send a record for {c.name}</button>
            </p>
            {open?.id === c.id && open.what === "agreements" && <Agreements childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "health" && <HealthForm childId={c.id} name={c.name} />}
            {open?.id === c.id && open.what === "docs" && <Documents childId={c.id} name={c.name} />}
          </section>
        )))}
        {tab === "more" && (
          <>
            <Calendar />
            <ParentSettings />
            <Notifications />
            <InstallHelp />
            <CloseAccount />
            <section aria-label="Account"><h2>Your account</h2><p>Signed in as {user.name}.</p><button onClick={onLogout}>Sign out</button></section>
          </>
        )}
        {tab === "today" && me && !child && <Announcements />}
        {tab === "today" && me && me.children.length === 0 && <p>No children are linked to your account yet. Please ask the front desk.</p>}
        {tab === "today" && me && !child && me.children.length > 0 && (
          <section aria-label="My children">
            <h2>My children</h2>
            <ul className="childlist">
              {me.children.map((c) => (
                <li key={c.id}>
                  <button className="childrow" onClick={() => { setKid(c.id); setOpen(null); window.scrollTo(0, 0); }}>
                    <span className="avatar" aria-hidden="true">{initials(c.name)}</span>
                    <span className="grow"><strong>{c.name}</strong><br /><small>{LABEL[c.today.status]}</small></span>
                    {c.unread_messages > 0 && <span className="badge" aria-label={`${c.unread_messages} unread messages`}>{c.unread_messages}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        {tab === "today" && me && child && (
          <section aria-label={child.name}>
            <p><button onClick={() => { setKid(null); setOpen(null); }}>All children</button></p>
            <h2>{child.name}</h2>
            <p><strong>{LABEL[child.today.status]}</strong>
              {child.today.checked_in_at && <> · in at {time(child.today.checked_in_at)}</>}
              {child.today.checked_out_at && <> · out at {time(child.today.checked_out_at)}{child.today.picked_up_by ? ` with ${child.today.picked_up_by}` : ""}</>}</p>
            {me.checkin_enabled && (child.today.status === "not_here_yet" || child.today.status === "picked_up" || child.today.status === "absent") && <button onClick={() => act(child.id, "check-in", child.name)}>Check {child.name} in</button>}
            {me.checkin_enabled && child.today.status === "here" && child.can_pickup && <button onClick={() => act(child.id, "check-out", child.name)}>Check {child.name} out</button>}
            {!me.checkin_enabled && <p><small>Please check in and out at the front desk.</small></p>}
            <p>
              <button onClick={() => showHistory(child.id)}>Recent days for {child.name}</button>{" "}
              <button onClick={() => setOpen({ id: child.id, what: "updates" })}>Daily updates for {child.name}</button>{" "}
              <button onClick={() => { setThread(child.id); setTab("messages"); setKid(null); }}>Messages about {child.name}{child.unread_messages ? ` (${child.unread_messages} new)` : ""}</button>{" "}
              <button onClick={() => setOpen({ id: child.id, what: "incidents" })}>Incident reports for {child.name}</button>{" "}
              <button onClick={() => setOpen({ id: child.id, what: "absence" })}>{child.name} will be away</button>{" "}
              <button onClick={() => setOpen({ id: child.id, what: "pickup" })}>Someone else picks up {child.name}</button>
            </p>
            {open?.id === child.id && open.what === "history" && (
              hist.length === 0 ? <p>No visits in the last two weeks.</p> : (
                <table aria-label={`Recent days for ${child.name}`}>
                  <thead><tr><th>Day</th><th>Status</th><th>In</th><th>Out</th></tr></thead>
                  <tbody>{hist.map((h, i) => <tr key={i}><td>{h.day}</td><td>{h.status === "absent" ? "Absent" : "Present"}</td><td>{time(h.checked_in_at)} {h.dropped_off_by && <small>{h.dropped_off_by}</small>}</td><td>{time(h.checked_out_at)} {h.picked_up_by && <small>{h.picked_up_by}</small>}</td></tr>)}</tbody>
                </table>
              )
            )}
            {open?.id === child.id && open.what === "updates" && (
              <>
                <p><label><input type="checkbox" checked={child.photo_consent} onChange={async (e) => { try { await api(`/api/parent/children/${child.id}/photo-consent`, "PUT", { photo_consent: e.target.checked }); load(); } catch (err) { setError((err as Error).message); } }} /> Teachers may add photos of {child.name} to daily updates</label></p>
                <Updates childId={child.id} name={child.name} />
              </>
            )}
            {open?.id === child.id && open.what === "incidents" && <Incidents childId={child.id} name={child.name} />}
            {open?.id === child.id && open.what === "absence" && <AbsenceForm childId={child.id} name={child.name} onChange={load} />}
            {open?.id === child.id && open.what === "pickup" && <PickupRequests childId={child.id} name={child.name} />}
          </section>
        )}
      </main>
      {me?.checkin_enabled && needsAction.length > 0 && tab !== "messages" && (
        <div className="checkinbar" role="region" aria-label="Check in or out">
          <span>{needsAction.length === 1 ? `${needsAction[0].name}: ${LABEL[needsAction[0].today.status]}` : "Check your children in or out"}</span>
          <button onClick={() => { if (needsAction.length === 1) { setTab("today"); setKid(needsAction[0].id); setOpen(null); } else goTab("today"); window.scrollTo(0, 0); }}>Check in/out</button>
        </div>
      )}
      <nav className="tabbar" aria-label="Main">
        {([["today", "Home"], ["messages", unread ? `Messages (${unread})` : "Messages"], ["pay", "Payments"], ["paperwork", "Paperwork"], ["more", "More"]] as [TabKey, string][]).map(([k, label]) => (
          <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => goTab(k)}>{label}</button>
        ))}
      </nav>
    </>
  );
}
