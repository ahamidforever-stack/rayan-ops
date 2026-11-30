import { useEffect, useState } from "react";
import { api, User } from "./api";
import { Badge } from "./Common";

type Shift = { id: number; date: string; start: string; end: string; break_start: string | null; break_end: string | null; room_id: number | null; confirmed: boolean };
type Mine = { published: boolean; shifts: Shift[] };
type Swap = { id: number; status: string; shift: string | null; requester_id: number; requester: string; colleague_id: number; colleague: string; note: string | null };

const monday = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + offset * 7);
  return d.toISOString().slice(0, 10);
};

export default function MySchedule({ user }: { user: User }) {
  const [offset, setOffset] = useState(0);
  const [mine, setMine] = useState<Mine | null>(null);
  const [swaps, setSwaps] = useState<Swap[]>([]);
  const [mates, setMates] = useState<{ user_id: number; name: string }[]>([]);
  const [pick, setPick] = useState<Record<number, string>>({});
  const [hrs, setHrs] = useState<{ total_hours: number; entries: { id: number; clock_in: string; clock_out: string | null; minutes: number }[] } | null>(null);
  const [msg, setMsg] = useState("");
  const manager = ["admin", "director", "office_assistant"].includes(user.role);

  const load = () => {
    api<Mine>(`/api/me/schedule?week_start=${monday(offset)}`).then(setMine);
    api<Swap[]>("/api/swaps").then(setSwaps);
    api<NonNullable<typeof hrs>>(`/api/me/time?week_start=${monday(offset)}`).then(setHrs);
  };
  useEffect(load, [offset]);
  useEffect(() => { api<typeof mates>("/api/me/colleagues").then(setMates); }, []);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); load(); } catch (e) { setMsg((e as Error).message); }
  };

  return (
    <section>
      <h2>My schedule</h2>
      <p className="ok">{msg}</p>
      <p>
        <button onClick={() => setOffset(offset - 1)}>Earlier week</button> Week of {monday(offset)}{" "}
        <button onClick={() => setOffset(offset + 1)}>Later week</button>{" "}
        <a href="/api/me/schedule.ics">Add my shifts to my calendar</a>
      </p>
      {mine && !mine.published && <p>This week has not been published yet.</p>}
      {mine && mine.published && mine.shifts.length === 0 && <p>You are not scheduled this week.</p>}
      {mine && mine.shifts.length > 0 && (
        <table>
          <thead><tr><th>Day</th><th>Time</th><th>Break</th><th /></tr></thead>
          <tbody>
            {mine.shifts.map((s) => (
              <tr key={s.id}>
                <td>{s.date}</td><td>{s.start}-{s.end}</td><td>{s.break_start ? `${s.break_start}-${s.break_end}` : "none"}</td>
                <td>
                  {s.confirmed ? <Badge status="approved" text="confirmed" /> : <button onClick={() => act(() => api(`/api/me/shifts/${s.id}/confirm`, "POST"), "Thank you, confirmed.")}>Confirm</button>}{" "}
                  <select aria-label="Colleague to ask" value={pick[s.id] ?? ""} onChange={(e) => setPick({ ...pick, [s.id]: e.target.value })}>
                    <option value="">Ask a colleague to take it</option>
                    {mates.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
                  </select>{" "}
                  <button disabled={!pick[s.id]} onClick={() => act(() => api("/api/swaps", "POST", { shift_id: s.id, colleague_id: Number(pick[s.id]) }), "Request sent to your colleague.")}>Send</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h3>My hours this week</h3>
      {hrs && <p>{hrs.total_hours} hours worked so far this week.{hrs.entries.length === 0 && " No clock-ins yet."}</p>}
      {hrs && hrs.entries.length > 0 && (
        <table>
          <thead><tr><th>In</th><th>Out</th><th>Length</th></tr></thead>
          <tbody>{hrs.entries.map((e) => <tr key={e.id}><td>{new Date(e.clock_in).toLocaleString()}</td><td>{e.clock_out ? new Date(e.clock_out).toLocaleString() : "still in"}</td><td>{Math.floor(e.minutes / 60)}h {e.minutes % 60}m</td></tr>)}</tbody>
        </table>
      )}
      <h3>Shift swaps</h3>
      {swaps.length === 0 ? <p>No swap requests.</p> : (
        <table>
          <thead><tr><th>Shift</th><th>From</th><th>To</th><th>Status</th><th /></tr></thead>
          <tbody>
            {swaps.map((w) => (
              <tr key={w.id}>
                <td>{w.shift}</td><td>{w.requester}</td><td>{w.colleague}</td><td>{w.status.replace(/_/g, " ")}</td>
                <td>
                  {w.status === "pending_colleague" && w.colleague_id === user.id && <>
                    <button onClick={() => act(() => api(`/api/swaps/${w.id}/respond`, "POST", { accept: true }), "Accepted. The director will approve it.")}>Accept</button>{" "}
                    <button onClick={() => act(() => api(`/api/swaps/${w.id}/respond`, "POST", { accept: false }), "Declined.")}>Decline</button></>}
                  {["pending_colleague", "pending_manager"].includes(w.status) && w.requester_id === user.id &&
                    <button onClick={() => act(() => api(`/api/swaps/${w.id}/cancel`, "POST"), "Cancelled.")}>Cancel</button>}
                  {w.status === "pending_manager" && manager && user.role !== "admin" && <>
                    <button onClick={() => act(() => api(`/api/swaps/${w.id}/decide`, "POST", { approve: true }), "Approved.")}>Approve</button>{" "}
                    <button onClick={() => act(() => api(`/api/swaps/${w.id}/decide`, "POST", { approve: false }), "Denied.")}>Deny</button></>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
