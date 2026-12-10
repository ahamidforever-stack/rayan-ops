import { useEffect, useState } from "react";
import { api, User } from "./api";

export type Row = {
  child_id: number; name: string; room: string | null; start: string | null; end: string | null;
  status: "expected" | "here" | "left" | "absent"; visit_id: number | null; checked_in_at: string | null;
  checked_out_at: string | null; dropped_off_by: string | null; picked_up_by: string | null; note: string | null;
  unscheduled: boolean; left_over_from: string | null; safety_alert: string[];
};
type Board = { day: string; children: Row[]; rooms: Record<string, { expected: number; here: number; left: number; absent: number }> };
type Option = { kind: "guardian" | "authorized"; id: number; name: string; relationship: string };

const time = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "");
const STATUS: Record<Row["status"], string> = { expected: "Expected", here: "Here", left: "Picked up", absent: "Absent" };

export function CheckOut({ row, manager, onDone, onCancel }: { row: Row; manager: boolean; onDone: (m: string) => void; onCancel: () => void }) {
  const [options, setOptions] = useState<Option[]>([]);
  const [choice, setChoice] = useState("");
  const [other, setOther] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { api<Option[]>(`/api/attendance/pickup-options/${row.child_id}`).then(setOptions).catch((e) => setError((e as Error).message)); }, [row.child_id]);
  async function go() {
    setError("");
    const body = choice === "override"
      ? { child_id: row.child_id, pickup_kind: "override", other_name: other, reason }
      : { child_id: row.child_id, pickup_kind: choice.split(":")[0], pickup_id: Number(choice.split(":")[1]) };
    try { await api("/api/attendance/check-out", "POST", body); onDone(`${row.name} picked up.`); }
    catch (e) { setError((e as Error).message); }
  }
  return (
    <div className="panel" role="group" aria-label={`Pick up ${row.name}`}>
      <strong>Who is picking up {row.name}?</strong>
      <div>
        <select aria-label="Person picking up" value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="">Choose a person</option>
          {options.map((o) => <option key={`${o.kind}:${o.id}`} value={`${o.kind}:${o.id}`}>{o.name} ({o.relationship})</option>)}
          {manager && <option value="override">Someone not on the list (director or office)</option>}
        </select>
      </div>
      {choice === "override" && (
        <div>
          <input placeholder="Person's name" value={other} onChange={(e) => setOther(e.target.value)} />{" "}
          <input placeholder="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      )}
      <button onClick={go} disabled={!choice}>Confirm pickup</button> <button onClick={onCancel}>Cancel</button>
      <p className="error" role="alert">{error}</p>
    </div>
  );
}

export default function Attendance({ user }: { user: User }) {
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [pickup, setPickup] = useState<Row | null>(null);
  const [from, setFrom] = useState<Record<number, string>>({});
  const load = () => api<Board>("/api/attendance/board").then(setBoard).catch((e) => setError((e as Error).message));
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, []);

  async function act(path: string, body: unknown, ok: string) {
    setError(""); setNote("");
    try { await api(path, "POST", body); setNote(ok); setPickup(null); load(); }
    catch (e) { setError((e as Error).message); }
  }
  async function voidVisit(row: Row) {
    const reason = window.prompt(`Why are you voiding this entry for ${row.name}?`);
    if (reason) await act(`/api/attendance/${row.visit_id}/void`, { reason }, "Entry voided.");
  }

  return (
    <section>
      <h2>Check-in and pickup {board && <small>{board.day}</small>} <button onClick={load}>Refresh</button></h2>
      <p className="ok" role="status">{note}</p>
      <p className="error" role="alert">{error}</p>
      {board && (
        <table aria-label="Counts by room">
          <thead><tr><th>Room</th><th>Here now</th><th>Expected</th><th>Picked up</th><th>Absent</th></tr></thead>
          <tbody>
            {Object.entries(board.rooms).map(([room, c]) => <tr key={room}><td>{room}</td><td><strong>{c.here}</strong></td><td>{c.expected}</td><td>{c.left}</td><td>{c.absent}</td></tr>)}
          </tbody>
        </table>
      )}
      {pickup && <CheckOut row={pickup} manager={manager} onCancel={() => setPickup(null)} onDone={(m) => { setNote(m); setPickup(null); load(); }} />}
      {board && board.children.length === 0 && <p>No children are expected today.</p>}
      {board && board.children.length > 0 && (
        <table aria-label="Children today">
          <thead><tr><th>Child</th><th>Room</th><th>Hours</th><th>Status</th><th>In</th><th>Out</th><th>Safety</th><th /></tr></thead>
          <tbody>
            {board.children.map((r) => (
              <tr key={r.child_id}>
                <td>{r.name}{r.unscheduled && <> <span className="badge">Not scheduled today</span></>}{r.left_over_from && <> <span className="badge bad">Still checked in from {r.left_over_from}</span></>}</td>
                <td>{r.room}</td>
                <td>{r.start ? `${r.start}-${r.end}` : ""}</td>
                <td>{STATUS[r.status]}</td>
                <td>{time(r.checked_in_at)} {r.dropped_off_by && <small>by {r.dropped_off_by}</small>}</td>
                <td>{time(r.checked_out_at)} {r.picked_up_by && <small>to {r.picked_up_by}</small>}</td>
                <td>{r.safety_alert.length > 0 && <span className="badge bad">{r.safety_alert.join(", ")}</span>}</td>
                <td>
                  {(r.status === "expected" || r.status === "absent" || r.status === "left") && (
                    <>
                      <input aria-label={`Dropped off by, ${r.name}`} placeholder="Dropped off by" value={from[r.child_id] ?? ""} onChange={(e) => setFrom({ ...from, [r.child_id]: e.target.value })} size={12} />{" "}
                      <button onClick={() => act("/api/attendance/check-in", { child_id: r.child_id, dropped_off_by: from[r.child_id] || undefined }, `${r.name} checked in.`)}>Check in {r.name}</button>{" "}
                    </>
                  )}
                  {r.status === "expected" && <button onClick={() => act("/api/attendance/absent", { child_id: r.child_id }, `${r.name} marked absent.`)}>Absent</button>}
                  {r.status === "here" && <button onClick={() => setPickup(r)}>Check out {r.name}</button>}{" "}
                  {manager && r.visit_id && r.status !== "expected" && <button onClick={() => voidVisit(r)}>Void</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p><small>A child can only be picked up by a parent marked "may pick up" or a listed pickup person. The list is kept on the Families screen.</small></p>
    </section>
  );
}
