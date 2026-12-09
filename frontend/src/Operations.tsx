import { useEffect, useState } from "react";
import { api } from "./api";

type Ratio = { open: boolean; rooms: { room: string; children: number; here: number; required: number; teachers_in: number; status: string; ratio_limit: number }[] };
type Cca = { follow_up_after_days: number; count: number; families: { lead_id: number; parent_name: string; child_name: string | null; status: string; days_in_status: number; needs_follow_up: boolean }[] };
type Callouts = { count: number; open: { shift_id: number; date: string; start: string; end: string; room: string | null; called_out: string; substitutes_first: { user_id: number; name: string; job_title: string; hours_this_week: number; phone: string | null }[] }[] };
type Attention = { overdue: number; unstaffed: number; items: { id: number; time: string; task: string; room: string; user: string | null; status: string }[] };
type Sms = { switched_on: boolean; opted_in: number; opted_out: number };

export default function Operations() {
  const [ratio, setRatio] = useState<Ratio | null>(null);
  const [cca, setCca] = useState<Cca | null>(null);
  const [calls, setCalls] = useState<Callouts | null>(null);
  const [sms, setSms] = useState<Sms | null>(null);
  const [att, setAtt] = useState<Attention | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const load = () => {
    api<Ratio>("/api/extras/live-ratio").then(setRatio).catch((e) => setError((e as Error).message));
    api<Cca>("/api/extras/cca").then(setCca).catch(() => undefined);
    api<Callouts>("/api/extras/callouts").then(setCalls).catch(() => undefined);
    api<Attention>("/api/tasks/attention").then(setAtt).catch(() => undefined);
    api<Sms>("/api/sms/status").then(setSms).catch(() => undefined);
  };
  useEffect(load, []);
  const offers = async () => {
    const r = await api<{ offered_lead_ids: number[] }>("/api/extras/waitlist-offers/run", "POST");
    setNote(r.offered_lead_ids.length ? `${r.offered_lead_ids.length} offer(s) prepared and waiting for you in Review.` : "No offers prepared (the automatic setting is off, or no place is open).");
  };
  return (
    <>
      {error && <p className="error">{error}</p>}
      <section>
        <h2>Ratios right now <button onClick={load}>Refresh</button></h2>
        {!ratio ? <p>Loading...</p> : !ratio.open ? <p>The center is closed right now.</p> : (
          <table>
            <thead><tr><th>Room</th><th className="num">Children expected</th><th className="num">Children here now</th><th className="num">Teachers needed</th><th className="num">Teachers clocked in</th><th>Status</th></tr></thead>
            <tbody>{ratio.rooms.map((r) => (
              <tr key={r.room} className={r.status === "short" ? "overdue" : ""}><td>{r.room}</td><td className="num">{r.children}</td><td className="num">{r.here}</td><td className="num">{r.required}</td><td className="num">{r.teachers_in}</td><td>{r.status === "short" ? "Short" : r.status === "empty" ? "No children" : "OK"}</td></tr>
            ))}</tbody>
          </table>
        )}
      </section>
      <section>
        <h2>Classroom tasks needing attention</h2>
        {att && att.overdue + att.unstaffed === 0 && <p>Nothing overdue. Every task so far today is done, upcoming or within its grace time.</p>}
        {att && att.items.length > 0 && (
          <table>
            <thead><tr><th>Room</th><th>Time</th><th>Task</th><th>Assigned to</th><th>Status</th></tr></thead>
            <tbody>{att.items.map((i) => (
              <tr key={i.id} className="overdue"><td>{i.room}</td><td>{i.time}</td><td>{i.task}</td><td>{i.user ?? "Nobody scheduled"}</td><td>{i.status === "overdue" ? "Overdue" : "Nobody scheduled"}</td></tr>
            ))}</tbody>
          </table>
        )}
      </section>
      <section>
        <h2>Substitute call-outs {calls ? `(${calls.count})` : ""}</h2>
        {calls && calls.count === 0 && <p>No open call-outs.</p>}
        {calls && calls.open.map((c) => (
          <p key={c.shift_id}><b>{c.date} {c.start} to {c.end}{c.room ? `, ${c.room}` : ""}</b>: {c.called_out} called out. Try, in order: {c.substitutes_first.length ? c.substitutes_first.map((s) => `${s.name} (${s.job_title.replace("_", " ")}, ${s.hours_this_week} h this week${s.phone ? `, ${s.phone}` : ""})`).join("; ") : "nobody is free, see the Schedule tab"}.</p>
        ))}
      </section>
      <section>
        <h2>Child Care Assistance (CCA) {cca ? `(${cca.count})` : ""}</h2>
        {cca && cca.count === 0 && <p>No families are waiting on CCA approval.</p>}
        {cca && cca.count > 0 && (
          <table>
            <thead><tr><th>Family</th><th>Stage</th><th className="num">Days waiting</th><th>Follow up?</th></tr></thead>
            <tbody>{cca.families.map((f) => (
              <tr key={f.lead_id} className={f.needs_follow_up ? "overdue" : ""}><td>{f.parent_name}{f.child_name ? ` (${f.child_name})` : ""}</td><td>{f.status.replace(/_/g, " ")}</td><td className="num">{f.days_in_status}</td><td>{f.needs_follow_up ? `Yes, over ${cca.follow_up_after_days} days` : "Not yet"}</td></tr>
            ))}</tbody>
          </table>
        )}
      </section>
      <section>
        <h2>Waitlist offers</h2>
        <p>When a place opens, the next family on that room's list can be offered it. Offers always wait for your release in Review.</p>
        <button onClick={offers}>Prepare offers for open places now</button> {note && <span>{note}</span>}
      </section>
      <section>
        <h2>Text messages</h2>
        {sms && <p>Texting is <b>{sms.switched_on ? "ON" : "OFF"}</b>. {sms.opted_in} number(s) have a recorded opt-in; {sms.opted_out} opted out. No text is ever sent without an opt-in, and STOP is always honored.</p>}
      </section>
    </>
  );
}
