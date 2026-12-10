import { FormEvent, useEffect, useState } from "react";
import { api } from "./api";

type PR = { id: number; child: string; name: string; phone: string; relationship: string; day: string; note: string | null; status: string };
type D = { id: number; child: string; kind: string; filename: string; size: number; status: string };
type Del = { id: number; who: string; note: string | null; created_at: string };
type Ev = { id: number; title: string; day: string; start: string | null; end: string | null };

/** Director/admin answer one-time pickup requests; office reviews records and posts events. */
export default function FamilyDesk({ canDecide }: { canDecide: boolean }) {
  const [pr, setPr] = useState<PR[]>([]); const [docs, setDocs] = useState<D[]>([]); const [evs, setEvs] = useState<Ev[]>([]); const [dels, setDels] = useState<Del[]>([]);
  const [note, setNote] = useState(""); const [error, setError] = useState(""); const [why, setWhy] = useState<Record<string, string>>({});
  const [f, setF] = useState({ title: "", day: "", start: "", end: "", note: "" });
  const load = () => {
    api<PR[]>("/api/desk/pickup-requests").then(setPr).catch((e) => setError((e as Error).message));
    api<D[]>("/api/desk/documents").then(setDocs).catch(() => undefined);
    api<Ev[]>("/api/desk/events").then(setEvs).catch(() => undefined);
    if (canDecide) api<Del[]>("/api/desk/deletion-requests").then(setDels).catch(() => undefined);
  };
  useEffect(load, []);
  const run = async (fn: () => Promise<unknown>, ok: string) => { try { await fn(); setNote(ok); setError(""); load(); } catch (e) { setError((e as Error).message); setNote(""); } };
  async function addEvent(e: FormEvent) {
    e.preventDefault();
    await run(() => api("/api/desk/events", "POST", { title: f.title, day: f.day, start: f.start || null, end: f.end || null, note: f.note || null }), "Event added to the family calendar.");
    setF({ title: "", day: "", start: "", end: "", note: "" });
  }
  return (
    <section aria-label="Family desk">
      <h2>Family desk</h2>
      {note && <p role="status">{note}</p>}{error && <p role="alert" className="error">{error}</p>}
      <h3>One-time pickup requests</h3>
      {pr.length === 0 ? <p>No requests are waiting.</p> : (
        <table aria-label="Pickup requests"><thead><tr><th>Child</th><th>Person</th><th>Day</th><th>Answer</th></tr></thead><tbody>
          {pr.map((r) => (
            <tr key={r.id}><td>{r.child}</td><td>{r.name} ({r.relationship}), {r.phone}{r.note ? <><br /><small>{r.note}</small></> : null}</td><td>{r.day}</td>
              <td>{canDecide ? <>
                <button onClick={() => run(() => api(`/api/desk/pickup-requests/${r.id}/decide`, "POST", { approve: true }), `Approved for ${r.day}. Staff will see this person on that day only.`)}>Approve {r.name}</button>{" "}
                <input aria-label={`Reason for ${r.name}`} placeholder="Reason if not approved" value={why[`p${r.id}`] ?? ""} onChange={(e) => setWhy({ ...why, [`p${r.id}`]: e.target.value })} />{" "}
                <button onClick={() => run(() => api(`/api/desk/pickup-requests/${r.id}/decide`, "POST", { approve: false, note: why[`p${r.id}`] ?? "" }), "Request declined.")}>Decline {r.name}</button></> : <small>Waiting for the director</small>}</td></tr>
          ))}
        </tbody></table>
      )}
      <h3>Records from families</h3>
      {docs.length === 0 ? <p>No records are waiting for review.</p> : (
        <table aria-label="Records"><thead><tr><th>Child</th><th>Record</th><th>Review</th></tr></thead><tbody>
          {docs.map((d) => (
            <tr key={d.id}><td>{d.child}</td><td><a href={`/api/desk/documents/${d.id}/file`}>{d.kind} ({Math.ceil(d.size / 1024)} KB)</a></td>
              <td><button onClick={() => run(() => api(`/api/desk/documents/${d.id}/review`, "POST", { accept: true }), "Record accepted. Update the child's health record if needed.")}>Accept {d.kind} for {d.child}</button>{" "}
                <input aria-label={`Note for ${d.child} ${d.kind}`} placeholder="What is wrong?" value={why[`d${d.id}`] ?? ""} onChange={(e) => setWhy({ ...why, [`d${d.id}`]: e.target.value })} />{" "}
                <button onClick={() => run(() => api(`/api/desk/documents/${d.id}/review`, "POST", { accept: false, note: why[`d${d.id}`] ?? "" }), "Family will be told it needs another look.")}>Send back {d.kind} for {d.child}</button></td></tr>
          ))}
        </tbody></table>
      )}
      {canDecide && (
        <>
          <h3>Requests to close a parent account</h3>
          {dels.length === 0 ? <p>No requests are waiting.</p> : (
            <table aria-label="Account closing requests"><thead><tr><th>Parent</th><th>Note</th><th>Answer</th></tr></thead><tbody>
              {dels.map((d) => (
                <tr key={d.id}><td>{d.who}</td><td>{d.note ?? ""}</td>
                  <td><button onClick={() => run(() => api(`/api/desk/deletion-requests/${d.id}/decide`, "POST", { complete: true }), "Account closed. The child's records and the family contact entry were kept.")}>Close account for {d.who}</button>{" "}
                    <input aria-label={`Reason for ${d.who}`} placeholder="Reason if not closed" value={why[`x${d.id}`] ?? ""} onChange={(e) => setWhy({ ...why, [`x${d.id}`]: e.target.value })} />{" "}
                    <button onClick={() => run(() => api(`/api/desk/deletion-requests/${d.id}/decide`, "POST", { complete: false, note: why[`x${d.id}`] ?? "" }), "Request declined.")}>Decline for {d.who}</button></td></tr>
              ))}
            </tbody></table>
          )}
        </>
      )}
      <h3>Family calendar events</h3>
      <form onSubmit={addEvent}>
        <label>Title <input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required minLength={2} /></label>{" "}
        <label>Day <input type="date" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })} required /></label>{" "}
        <label>Start <input type="time" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></label>{" "}
        <label>End <input type="time" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></label>{" "}
        <label>Note <input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>{" "}
        <button type="submit">Add event</button>
      </form>
      {evs.length > 0 && <ul aria-label="Events">{evs.map((e) => <li key={e.id}>{e.day} {e.title}{e.start ? `, ${e.start}` : ""} <button onClick={() => run(() => api(`/api/desk/events/${e.id}/void`, "POST"), "Event removed.")}>Remove {e.title}</button></li>)}</ul>}
    </section>
  );
}
