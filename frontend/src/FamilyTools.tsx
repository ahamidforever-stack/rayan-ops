import { FormEvent, useEffect, useState } from "react";
import { api, upload } from "./api";

type Absence = { id: number; day: string; reason: string | null };
type Pickup = { id: number; name: string; day: string; status: string; decision_note: string | null };
type Doc = { id: number; kind: string; filename: string; status: string; review_note: string | null };
const KIND: Record<string, string> = { immunization: "Immunization record", physical: "Physical exam form", other: "Other" };
const STATUS: Record<string, string> = { received: "Received, waiting for review", accepted: "Accepted", rejected: "Needs another look", pending: "Waiting for the center", approved: "Approved", denied: "Not approved", cancelled: "Cancelled" };
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function useMsg() {
  const [note, setNote] = useState(""); const [error, setError] = useState("");
  return { note, error, ok: (m: string) => { setNote(m); setError(""); }, fail: (e: unknown) => { setError((e as Error).message); setNote(""); },
    show: <>{note && <p role="status">{note}</p>}{error && <p role="alert" className="error">{error}</p>}</> };
}

/** "My child will not come": one tap for today or a day ahead. */
export function AbsenceForm({ childId, name, onChange }: { childId: number; name: string; onChange?: () => void }) {
  const [rows, setRows] = useState<Absence[]>([]);
  const [day, setDay] = useState(iso(new Date())); const [reason, setReason] = useState("");
  const m = useMsg();
  const load = () => api<Absence[]>(`/api/parent/children/${childId}/absences`).then(setRows).catch(m.fail);
  useEffect(() => { load(); }, [childId]);
  async function send(e: FormEvent) {
    e.preventDefault();
    try { await api(`/api/parent/children/${childId}/absences`, "POST", { day, reason: reason || null }); m.ok(`Thank you. We know ${name} will be away.`); setReason(""); load(); onChange?.(); } catch (x) { m.fail(x); }
  }
  async function cancel(id: number) {
    try { await api(`/api/parent/children/${childId}/absences/${id}/cancel`, "POST"); m.ok("Report cancelled."); load(); onChange?.(); } catch (x) { m.fail(x); }
  }
  return (
    <section aria-label={`Report an absence for ${name}`}>
      <h3>{name} will be away</h3>
      <form onSubmit={send}>
        <label>Day <input type="date" value={day} min={iso(new Date())} onChange={(e) => setDay(e.target.value)} required /></label>{" "}
        <label>Reason (optional) <input value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} /></label>{" "}
        <button type="submit">Tell the center</button>
      </form>
      {m.show}
      {rows.length > 0 && <ul aria-label="Reported days">{rows.map((r) => <li key={r.id}>{r.day}{r.reason ? `: ${r.reason}` : ""} <button onClick={() => cancel(r.id)}>Cancel</button></li>)}</ul>}
    </section>
  );
}

/** Ask for someone not on the pickup list to collect the child on one day. */
export function PickupRequests({ childId, name }: { childId: number; name: string }) {
  const [rows, setRows] = useState<Pickup[]>([]);
  const [f, setF] = useState({ name: "", phone: "", relationship: "", day: iso(new Date()), note: "" });
  const m = useMsg();
  const load = () => api<Pickup[]>(`/api/parent/children/${childId}/pickup-requests`).then(setRows).catch(m.fail);
  useEffect(() => { load(); }, [childId]);
  async function send(e: FormEvent) {
    e.preventDefault();
    try { await api(`/api/parent/children/${childId}/pickup-requests`, "POST", { ...f, relationship: f.relationship || "other", note: f.note || null }); m.ok("Request sent. The center will answer before pickup. The person must bring photo ID."); setF({ ...f, name: "", phone: "", note: "" }); load(); } catch (x) { m.fail(x); }
  }
  async function cancel(id: number) {
    try { await api(`/api/parent/children/${childId}/pickup-requests/${id}/cancel`, "POST"); load(); } catch (x) { m.fail(x); }
  }
  return (
    <section aria-label={`One-time pickup for ${name}`}>
      <h3>Someone else is picking up {name}</h3>
      <form onSubmit={send}>
        <label>Full name <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>{" "}
        <label>Phone <input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} required /></label>{" "}
        <label>Relationship <input value={f.relationship} onChange={(e) => setF({ ...f, relationship: e.target.value })} /></label>{" "}
        <label>Day <input type="date" value={f.day} min={iso(new Date())} onChange={(e) => setF({ ...f, day: e.target.value })} required /></label>{" "}
        <label>Note <input value={f.note} maxLength={300} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>{" "}
        <button type="submit">Ask the center</button>
      </form>
      {m.show}
      {rows.length > 0 && <ul aria-label="Pickup requests">{rows.map((r) => <li key={r.id}>{r.name}, {r.day}: <strong>{STATUS[r.status] ?? r.status}</strong>{r.decision_note ? ` (${r.decision_note})` : ""}{r.status === "pending" && <> <button onClick={() => cancel(r.id)}>Cancel</button></>}</li>)}</ul>}
    </section>
  );
}

/** Upload a record (PDF or photo). The center reviews it. */
export function Documents({ childId, name }: { childId: number; name: string }) {
  const [rows, setRows] = useState<Doc[]>([]);
  const [kind, setKind] = useState("immunization"); const [file, setFile] = useState<File | null>(null);
  const m = useMsg();
  const load = () => api<Doc[]>(`/api/parent/children/${childId}/documents`).then(setRows).catch(m.fail);
  useEffect(() => { load(); }, [childId]);
  async function send(e: FormEvent) {
    e.preventDefault();
    if (!file) { m.fail(new Error("Choose a file first")); return; }
    try { await upload(`/api/parent/children/${childId}/documents`, file, { kind }); m.ok("File received. The center will review it."); setFile(null); (e.target as HTMLFormElement).reset(); load(); } catch (x) { m.fail(x); }
  }
  return (
    <section aria-label={`Records for ${name}`}>
      <h3>Send a record for {name}</h3>
      <form onSubmit={send}>
        <label>What is it? <select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>{" "}
        <label>File (PDF or photo) <input type="file" accept="application/pdf,image/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>{" "}
        <button type="submit">Send</button>
      </form>
      {m.show}
      {rows.length > 0 && <ul aria-label="Sent records">{rows.map((r) => <li key={r.id}>{KIND[r.kind]}: {STATUS[r.status]}{r.review_note ? ` (${r.review_note})` : ""}</li>)}</ul>}
    </section>
  );
}

type Del = { id: number; status: string; note: string | null; decision_note: string | null } | null;

/** Ask the center to close the parent's own login. The center answers; records the law requires stay. */
export function CloseAccount() {
  const [req, setReq] = useState<Del>(null); const [note, setNote] = useState("");
  const m = useMsg();
  const load = () => api<{ request: Del }>("/api/parent/account-deletion").then((r) => setReq(r.request)).catch(m.fail);
  useEffect(() => { load(); }, []);
  async function ask(e: FormEvent) {
    e.preventDefault();
    try { await api("/api/parent/account-deletion", "POST", { note: note || null }); m.ok("Your request was sent. The director will answer."); setNote(""); load(); } catch (x) { m.fail(x); }
  }
  async function cancel() { try { await api("/api/parent/account-deletion/cancel", "POST"); m.ok("Request cancelled."); load(); } catch (x) { m.fail(x); } }
  return (
    <section aria-label="Close my account">
      <h2>Close my account</h2>
      <p>You can ask the center to close your login. Your sign-in and notification devices are removed. The center must keep your child's records, signed agreements and billing history as required by licensing and tax rules, so those are not deleted by this request.</p>
      {req?.status === "requested" ? (
        <p>Your request is waiting for the center. <button onClick={cancel}>Cancel my request</button></p>
      ) : (
        <>
          {req && req.status === "declined" && <p>Your last request could not be completed{req.decision_note ? `: ${req.decision_note}` : ""}.</p>}
          <form onSubmit={ask}>
            <label>Anything you want us to know (optional) <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} /></label>{" "}
            <button type="submit">Ask the center to close my account</button>
          </form>
        </>
      )}
      {m.show}
    </section>
  );
}

type Cal = { closed: { day: string; reason: string | null }[]; events: { id: number; title: string; day: string; start: string | null; end: string | null; note: string | null }[]; my_absences: { day: string; child: string; reason: string | null }[]; my_pickups: { day: string; child: string; name: string }[] };

/** Closures, events, and the family's own reported days in date order. */
export function Calendar() {
  const [cal, setCal] = useState<Cal | null>(null); const [error, setError] = useState("");
  useEffect(() => { api<Cal>("/api/parent/calendar").then(setCal).catch((e) => setError((e as Error).message)); }, []);
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!cal) return <p>Loading the calendar…</p>;
  const items = [
    ...cal.closed.map((c) => ({ day: c.day, text: `Center closed${c.reason ? `: ${c.reason}` : ""}`, sort: "0" })),
    ...cal.events.map((e) => ({ day: e.day, text: `${e.title}${e.start ? `, ${e.start}${e.end ? " to " + e.end : ""}` : ""}${e.note ? `. ${e.note}` : ""}`, sort: e.start ?? "1" })),
    ...cal.my_absences.map((a) => ({ day: a.day, text: `${a.child} will be away${a.reason ? ` (${a.reason})` : ""}`, sort: "2" })),
    ...cal.my_pickups.map((p) => ({ day: p.day, text: `${p.name} will pick up ${p.child}`, sort: "3" })),
  ].sort((a, b) => (a.day + a.sort).localeCompare(b.day + b.sort));
  return (
    <section aria-label="Calendar">
      <h2>Calendar</h2>
      {items.length === 0 ? <p>Nothing is scheduled yet.</p> : <ul>{items.map((i, k) => <li key={k}><strong>{i.day}</strong> {i.text}</li>)}</ul>}
    </section>
  );
}
