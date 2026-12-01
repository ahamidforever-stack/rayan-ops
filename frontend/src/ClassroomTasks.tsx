import { useEffect, useState } from "react";
import { api, Room, User } from "./api";
import { Badge } from "./Common";

type Row = {
  id: number; task: string; room: string; room_id: number; time: string; part_label: string | null;
  user_id: number | null; user: string | null; assigned_by: string; flag: string | null; status: string;
  done_at: string | null; done_by: string | null; note: string | null; confirmed: boolean; notes: string | null;
};
type MyDayData = { date: string; tasks: Row[]; done: number; total: number };
type Board = {
  date: string; open_day: boolean; published: boolean; overdue_minutes: number;
  totals: { total: number; done: number; overdue: number; unstaffed: number; upcoming: number };
  rooms: { room: string; total: number; done: number; tasks: Row[] }[];
};
type Routine = {
  id: number; room_id: number; room: string; name: string; time_of_day: string; parts: number;
  part_label: string | null; notes: string | null; active: boolean; confirmed: boolean;
};

const clock = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";
const statusText: Record<string, string> = {
  done: "Done", overdue: "Overdue", due: "Due now", upcoming: "Later today", unstaffed: "Nobody scheduled",
};

/** A teacher's own checklist for today. */
export function MyDay() {
  const [data, setData] = useState<MyDayData | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  const load = () => { api<MyDayData>("/api/tasks/me").then(setData).catch((e) => setMsg((e as Error).message)); };
  useEffect(load, []);
  const act = async (fn: () => Promise<unknown>) => {
    try { await fn(); setMsg(""); load(); } catch (e) { setMsg((e as Error).message); }
  };
  return (
    <section>
      <h2>My day {data ? `(${data.done} of ${data.total} done)` : ""} <button onClick={load}>Refresh</button></h2>
      {msg && <p className="error">{msg}</p>}
      {data && data.total === 0 && <p>You have no classroom tasks today. Tasks appear once the week's schedule is published and you are scheduled in a room.</p>}
      {data && data.total > 0 && (
        <table>
          <caption className="sr-only">My classroom tasks for today</caption>
          <thead><tr><th>Time</th><th>Task</th><th>Status</th><th>Note (optional)</th><th>Action</th></tr></thead>
          <tbody>
            {data.tasks.map((t) => (
              <tr key={t.id} className={t.status === "done" ? "task-done" : t.status === "overdue" ? "overdue" : ""}>
                <td>{t.time}</td>
                <td>{t.task}{t.part_label ? ` (${t.part_label})` : ""}<br /><small>{t.room}{t.flag === "doubled_up" ? ", you are covering more than one part today" : ""}</small></td>
                <td><Badge status={t.status} text={statusText[t.status]} />{t.done_at ? ` ${clock(t.done_at)}` : ""}</td>
                <td>{t.status === "done" ? (t.note ?? "") : (
                  <input aria-label={`Note for ${t.task} at ${t.time}`} maxLength={300} value={notes[t.id] ?? ""} onChange={(e) => setNotes({ ...notes, [t.id]: e.target.value })} />
                )}</td>
                <td>{t.status === "done" ? (
                  <button onClick={() => act(() => api(`/api/tasks/assignments/${t.id}/undo`, "POST"))}>Undo</button>
                ) : (
                  <button onClick={() => act(() => api(`/api/tasks/assignments/${t.id}/done`, "POST", { note: notes[t.id] || null }))}>Mark done: {t.task}</button>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** Director and office: today's board, hand tasks to someone else, edit the routines. */
export default function RoomTasks({ user }: { user: User }) {
  const [day, setDay] = useState(new Date().toLocaleDateString("en-CA"));
  const [board, setBoard] = useState<Board | null>(null);
  const [staff, setStaff] = useState<{ id: number; name: string }[]>([]);
  const [msg, setMsg] = useState("");
  const [showEditor, setShowEditor] = useState(false);
  const load = () => { api<Board>(`/api/tasks/board?date=${day}`).then(setBoard).catch((e) => setMsg((e as Error).message)); };
  useEffect(load, [day]);
  useEffect(() => { api<typeof staff>("/api/tasks/staff").then(setStaff).catch(() => undefined); }, []);
  const act = async (fn: () => Promise<unknown>, ok = "") => {
    try { await fn(); setMsg(ok); load(); } catch (e) { setMsg((e as Error).message); }
  };
  return (
    <>
      <section>
        <h2>Room tasks</h2>
        <p>
          <label>Day <input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>{" "}
          <button onClick={load}>Refresh</button>{" "}
          <button onClick={() => setShowEditor(!showEditor)}>{showEditor ? "Hide routines" : "Edit routines"}</button>
        </p>
        {msg && <p className="error">{msg}</p>}
        {board && !board.published && <p>No published schedule for this day, so no tasks have been assigned yet.</p>}
        {board && board.published && (
          <p>
            <b>{board.totals.done}</b> of <b>{board.totals.total}</b> done.{" "}
            {board.totals.overdue > 0 && <Badge status="overdue" text={`${board.totals.overdue} overdue (over ${board.overdue_minutes} min late)`} />}{" "}
            {board.totals.unstaffed > 0 && <Badge status="unstaffed" text={`${board.totals.unstaffed} with nobody scheduled`} />}
          </p>
        )}
        {board?.rooms.map((r) => (
          <div key={r.room}>
            <h3>{r.room}: {r.done} of {r.total} done</h3>
            <table>
              <thead><tr><th>Time</th><th>Task</th><th>Assigned to</th><th>Status</th><th>Done by, when</th><th>Note</th><th>Change</th></tr></thead>
              <tbody>
                {r.tasks.map((t) => (
                  <tr key={t.id} className={t.status === "overdue" || t.status === "unstaffed" ? "overdue" : t.status === "done" ? "task-done" : ""}>
                    <td>{t.time}</td>
                    <td>{t.task}{t.part_label ? ` (${t.part_label})` : ""}{!t.confirmed && <> <Badge status="draft" text="sample" /></>}</td>
                    <td>{t.user ?? "Nobody scheduled"}{t.flag === "doubled_up" ? " (covering more than one part)" : ""}{t.flag === "not_in_room" ? " (not scheduled in this room then)" : ""}{t.assigned_by !== "system" ? " (set by hand)" : ""}</td>
                    <td><Badge status={t.status} text={statusText[t.status]} /></td>
                    <td>{t.done_at ? `${t.done_by}, ${clock(t.done_at)}` : ""}</td>
                    <td>{t.note ?? ""}</td>
                    <td>
                      {t.status !== "done" && (
                        <select aria-label={`Assign ${t.task} at ${t.time}`} value={t.user_id ?? ""} onChange={(e) => act(() => api(`/api/tasks/assignments/${t.id}/reassign`, "POST", { user_id: e.target.value ? Number(e.target.value) : null }))}>
                          <option value="">Automatic</option>
                          {staff.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                        </select>
                      )}
                      {t.status === "done" && <button onClick={() => act(() => api(`/api/tasks/assignments/${t.id}/undo`, "POST"))}>Undo tick</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>
      {showEditor && <RoutineEditor user={user} />}
    </>
  );
}

function RoutineEditor({ user }: { user: User }) {
  const [rows, setRows] = useState<Routine[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [msg, setMsg] = useState("");
  const [draft, setDraft] = useState({ room_id: 0, name: "", time_of_day: "09:00", parts: 1, part_label: "" });
  const isDirector = user.role === "director" || user.role === "admin";
  const load = () => { api<Routine[]>("/api/tasks/routines").then(setRows); };
  useEffect(() => {
    load();
    api<{ rooms: Room[] }>("/api/rooms").then((r) => { setRooms(r.rooms); setDraft((d) => ({ ...d, room_id: r.rooms[0]?.id ?? 0 })); });
  }, []);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); load(); } catch (e) { setMsg((e as Error).message); }
  };
  const save = (r: Routine, patch: Partial<Routine>) => {
    const n = { ...r, ...patch };
    return act(() => api(`/api/tasks/routines/${r.id}`, "PUT", { room_id: n.room_id, name: n.name, time_of_day: n.time_of_day, parts: n.parts, part_label: n.part_label || null, notes: n.notes, active: n.active }), "Saved.");
  };
  return (
    <section>
      <h2>Daily routines</h2>
      <p>These are starting routines. Change names, times and the number of parts (for example three diaper sets) any time. Tasks marked <Badge status="draft" text="sample" /> are waiting for the director to confirm them. Changes apply to today's list straight away.</p>
      {msg && <p className="ok">{msg}</p>}
      {rooms.map((room) => (
        <div key={room.id}>
          <h3>{room.name} {isDirector && <button onClick={() => act(() => api(`/api/tasks/routines/confirm-room/${room.id}`, "POST"), `${room.name} routine confirmed.`)}>Confirm the whole {room.name} routine</button>}</h3>
          <table>
            <thead><tr><th>Time</th><th>Task</th><th>Parts</th><th>Part name</th><th>Active</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              {rows.filter((r) => r.room_id === room.id).map((r) => (
                <tr key={r.id}>
                  <td><input type="time" aria-label={`Time for ${r.name}`} defaultValue={r.time_of_day} onBlur={(e) => e.target.value !== r.time_of_day && save(r, { time_of_day: e.target.value })} /></td>
                  <td><input aria-label={`Name of task ${r.name}`} defaultValue={r.name} onBlur={(e) => e.target.value !== r.name && save(r, { name: e.target.value })} /></td>
                  <td><input type="number" min={1} max={8} aria-label={`Parts for ${r.name}`} defaultValue={r.parts} style={{ width: 60 }} onBlur={(e) => Number(e.target.value) !== r.parts && save(r, { parts: Number(e.target.value) })} /></td>
                  <td><input aria-label={`Part name for ${r.name}`} defaultValue={r.part_label ?? ""} style={{ width: 80 }} placeholder="set" onBlur={(e) => e.target.value !== (r.part_label ?? "") && save(r, { part_label: e.target.value })} /></td>
                  <td><input type="checkbox" aria-label={`${r.name} is active`} checked={r.active} onChange={(e) => save(r, { active: e.target.checked })} /></td>
                  <td>{r.confirmed ? <Badge status="approved" text="Confirmed" /> : <Badge status="draft" text="Sample" />}</td>
                  <td>
                    {isDirector && !r.confirmed && <button onClick={() => act(() => api(`/api/tasks/routines/${r.id}/confirm`, "POST"), "Confirmed.")}>Confirm: {r.name}</button>}{" "}
                    <button onClick={() => act(() => api(`/api/tasks/routines/${r.id}`, "DELETE"), "Removed.")}>Remove: {r.name}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      <h3>Add a task</h3>
      <form onSubmit={(e) => { e.preventDefault(); act(() => api("/api/tasks/routines", "POST", { ...draft, part_label: draft.part_label || null }), "Task added."); setDraft({ ...draft, name: "" }); }}>
        <label>Room <select value={draft.room_id} onChange={(e) => setDraft({ ...draft, room_id: Number(e.target.value) })}>{rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>{" "}
        <label>Task <input required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>{" "}
        <label>Time <input type="time" value={draft.time_of_day} onChange={(e) => setDraft({ ...draft, time_of_day: e.target.value })} /></label>{" "}
        <label>Parts <input type="number" min={1} max={8} value={draft.parts} onChange={(e) => setDraft({ ...draft, parts: Number(e.target.value) })} style={{ width: 60 }} /></label>{" "}
        <button type="submit">Add task</button>
      </form>
    </section>
  );
}
