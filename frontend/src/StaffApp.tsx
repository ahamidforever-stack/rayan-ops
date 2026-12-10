import { useCallback, useEffect, useRef, useState } from "react";
import { api, User } from "./api";
import { CheckOut, Row } from "./Attendance";
import Announcements from "./Announcements";
import StaffCare from "./StaffCare";
import StaffIncidents from "./StaffIncidents";
import StaffMessages from "./StaffMessages";
import Meals from "./Meals";
import Safety from "./Safety";
import MySchedule from "./MySchedule";
import { MyDay } from "./ClassroomTasks";
import { MyProfile } from "./Requests";
import InstallHelp from "./Install";
import Notifications from "./Notifications";

type Ratio = { room: string; children: number; here: number; required: number; teachers_in: number; status: string; ratio_limit: number };
type Today = { day: string; my_shifts: { shift_id: number; start: string; end: string; room_id: number | null; room: string | null }[]; my_rooms: string[]; ratio: { open: boolean; rooms: Ratio[] }; idle_lock_minutes: number };
type Board = { day: string; children: Row[] };

const time = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "");
const STATUS: Record<Row["status"], string> = { expected: "Expected", here: "Here", left: "Picked up", absent: "Absent" };

// Signs the person out after a quiet spell, including time spent with the app in the background.
function useIdleLock(minutes: number, onLock: () => void) {
  const last = useRef(Date.now());
  const lock = useRef(onLock);
  lock.current = onLock;
  useEffect(() => {
    if (!minutes) return;
    const limit = minutes * 60000;
    const touch = () => { last.current = Date.now(); };
    const check = () => { if (Date.now() - last.current > limit) lock.current(); };
    const events = ["pointerdown", "keydown", "touchstart", "scroll"];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const onVis = () => { if (document.visibilityState === "visible") check(); };
    document.addEventListener("visibilitychange", onVis);
    const t = setInterval(check, 15000);
    return () => { events.forEach((e) => window.removeEventListener(e, touch)); document.removeEventListener("visibilitychange", onVis); clearInterval(t); };
  }, [minutes]);
}

function RoomStatus({ rooms, mine }: { rooms: Ratio[]; mine: string[] }) {
  const list = rooms.filter((r) => mine.includes(r.room));
  if (!list.length) return null;
  return (
    <div className="roomstatus" role="status">
      {list.map((r) => (
        <p key={r.room} className={r.status === "short" ? "error" : "ok"}>
          <strong>{r.room}</strong>: {r.here} here, {r.teachers_in} of {r.required} teachers needed clocked in{r.status === "short" ? ". Short of teachers: tell the director." : ""}
        </p>
      ))}
    </div>
  );
}

function Roster({ today }: { today: Today | null }) {
  const [board, setBoard] = useState<Board | null>(null);
  const [all, setAll] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [pickup, setPickup] = useState<Row | null>(null);
  const load = useCallback(() => api<Board>("/api/attendance/board").then(setBoard).catch((e) => setError((e as Error).message)), []);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  const mine = today?.my_rooms ?? [];
  const showAll = all || mine.length === 0;
  const rows = (board?.children ?? []).filter((r) => showAll || (r.room !== null && mine.includes(r.room)));
  const order = { here: 0, expected: 1, absent: 2, left: 3 } as const;
  rows.sort((a, b) => order[a.status] - order[b.status] || a.name.localeCompare(b.name));

  async function act(path: string, body: unknown, ok: string) {
    setError(""); setNote("");
    try { await api(path, "POST", body); setNote(ok); setPickup(null); load(); } catch (e) { setError((e as Error).message); }
  }
  return (
    <section>
      <h2>Today {board && <small>{board.day}</small>}</h2>
      {today && today.my_shifts.length > 0 && <p>Your shift: {today.my_shifts.map((s) => `${s.start}-${s.end}${s.room ? ` in ${s.room}` : ""}`).join(", ")}</p>}
      {today && today.my_shifts.length === 0 && <p>No published shift for you today, so every room is shown.</p>}
      {today && <RoomStatus rooms={today.ratio.rooms} mine={mine} />}
      {mine.length > 0 && <p><label><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Show every room</label></p>}
      <p className="ok" role="status">{note}</p>
      <p className="error" role="alert">{error}</p>
      {pickup && <CheckOut row={pickup} manager={false} onCancel={() => setPickup(null)} onDone={(m) => { setNote(m); setPickup(null); load(); }} />}
      {board && rows.length === 0 && <p>No children are expected{showAll ? "" : " in your room"} today.</p>}
      <ul className="kids">
        {rows.map((r) => (
          <li key={r.child_id} className={`kid ${r.status}`}>
            <div className="kidhead">
              <strong>{r.name}</strong> <span className={`badge ${r.status === "here" ? "ok" : ""}`}>{STATUS[r.status]}</span>
              {r.safety_alert.length > 0 && <span className="badge bad">{r.safety_alert.join(", ")}</span>}
              {r.unscheduled && <span className="badge">Not scheduled today</span>}
              {r.left_over_from && <span className="badge bad">Still checked in from {r.left_over_from}</span>}
            </div>
            <small>{showAll && r.room ? `${r.room} · ` : ""}{r.start ? `${r.start}-${r.end}` : ""}{r.checked_in_at ? ` · in ${time(r.checked_in_at)}` : ""}{r.checked_out_at ? ` · out ${time(r.checked_out_at)}` : ""}{r.picked_up_by ? ` to ${r.picked_up_by}` : ""}</small>
            <div className="kidact">
              {(r.status === "expected" || r.status === "absent" || r.status === "left") && <button onClick={() => act("/api/attendance/check-in", { child_id: r.child_id }, `${r.name} checked in.`)}>Check in {r.name}</button>}
              {r.status === "expected" && <button className="secondary" onClick={() => act("/api/attendance/absent", { child_id: r.child_id }, `${r.name} marked absent.`)}>Absent</button>}
              {r.status === "here" && <button onClick={() => setPickup(r)}>Check out {r.name}</button>}
            </div>
          </li>
        ))}
      </ul>
      <p><small>Pickup is only allowed for a parent marked "may pick up" or a listed pickup person; the list appears when you check a child out. For anyone else, ask the director or office.</small></p>
      <p><button className="secondary" onClick={load}>Refresh</button></p>
    </section>
  );
}

type MoreKey = "menu" | "alerts" | "incidents" | "announce" | "safety" | "meals" | "me" | "install";

function More({ user, onLogout, fullSite }: { user: User; onLogout: () => void; fullSite: () => void }) {
  const [page, setPage] = useState<MoreKey>("menu");
  if (page === "menu") {
    return (
      <section>
        <h2>More</h2>
        <ul className="menu">
          <li><button onClick={() => setPage("incidents")}>Incidents</button></li>
          <li><button onClick={() => setPage("announce")}>Announcements</button></li>
          <li><button onClick={() => setPage("safety")}>Safety checks</button></li>
          <li><button onClick={() => setPage("meals")}>Meals</button></li>
          <li><button onClick={() => setPage("me")}>My training and requests</button></li>
          <li><button onClick={() => setPage("alerts")}>Notifications</button></li>
          <li><button onClick={() => setPage("install")}>Add to Home Screen</button></li>
          <li><button className="secondary" onClick={fullSite}>Open the full site</button></li>
          <li><button className="secondary" onClick={onLogout}>Sign out</button></li>
        </ul>
        <p><small>Signed in as {user.name}. The app signs you out after a few quiet minutes to protect children's information.</small></p>
      </section>
    );
  }
  return (
    <>
      <p><button className="secondary" onClick={() => setPage("menu")}>Back to More</button></p>
      {page === "incidents" && <StaffIncidents />}
      {page === "announce" && <Announcements user={user} />}
      {page === "safety" && <Safety user={user} />}
      {page === "meals" && <Meals user={user} />}
      {page === "me" && <MyProfile />}
      {page === "alerts" && <Notifications staff />}
      {page === "install" && <InstallHelp />}
    </>
  );
}

export default function StaffApp({ user, onLogout, fullSite }: { user: User; onLogout: () => void; fullSite: () => void }) {
  const [tab, setTab] = useState<"today" | "care" | "messages" | "day" | "more">("today");
  const [waiting, setWaiting] = useState(0);
  useEffect(() => {
    const go = (t: string) => { const k = ({ today: "today", messages: "messages", day: "day", more: "more", care: "care" } as Record<string, typeof tab>)[t]; if (k) setTab(k); };
    const q = new URLSearchParams(window.location.search).get("tab");
    if (q) go(q);
    const onMsg = (e: MessageEvent) => { if (e.data && typeof e.data.openTab === "string") go(e.data.openTab); };
    navigator.serviceWorker?.addEventListener("message", onMsg);
    return () => navigator.serviceWorker?.removeEventListener("message", onMsg);
  }, []);
  const refreshWaiting = useCallback(() => { api<unknown[]>("/api/care/messages/waiting").then((r) => setWaiting(r.length)).catch(() => undefined); }, []);
  useEffect(() => { refreshWaiting(); const t = setInterval(refreshWaiting, 60000); return () => clearInterval(t); }, [refreshWaiting]);
  const [today, setToday] = useState<Today | null>(null);
  useEffect(() => { api<Today>("/api/staff-app/today").then(setToday).catch(() => undefined); }, []);
  useIdleLock(today?.idle_lock_minutes ?? 0, onLogout);
  const tabs: [typeof tab, string][] = [["today", "Today"], ["care", "Care"], ["messages", "Messages"], ["day", "My day"], ["more", "More"]];
  return (
    <div className="staffapp">
      <header><strong>Rayan Academy</strong> <span>{user.name}</span></header>
      <main>
        {tab === "today" && <Roster today={today} />}
        {tab === "care" && <StaffCare mine={{ room_ids: (today?.my_shifts ?? []).map((s) => s.room_id).filter((x): x is number => x !== null), names: today?.my_rooms ?? [] }} />}
        {tab === "messages" && <StaffMessages onChanged={refreshWaiting} />}
        {tab === "day" && <><MyDay /><MySchedule user={user} /></>}
        {tab === "more" && <More user={user} onLogout={onLogout} fullSite={fullSite} />}
      </main>
      <nav className="tabbar" aria-label="Main">
        {tabs.map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{l}{k === "messages" && waiting > 0 ? ` (${waiting})` : ""}</button>)}
      </nav>
    </div>
  );
}
