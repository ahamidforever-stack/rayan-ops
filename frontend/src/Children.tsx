import { useEffect, useState } from "react";
import { api, DAYS, Room } from "./api";
import { Badge } from "./Common";

type Slot = { weekday: number; start: string; end: string };
type Child = {
  id: number; name: string; dob: string; months: number; room_id: number | null; transition: boolean;
  active: boolean; slots: Slot[]; enrolled_from: string | null; enrolled_until: string | null;
  room_override_id: number | null; lead_id: number | null; notes: string | null;
};
type Move = { child_id: number; name: string; date: string; from: string; to: string };
type Summary = { enrolled: number; capacity: number; warnings: string[]; rooms: { room: string; peak_children: number; capacity: number }[] };

const blank = (): Omit<Child, "id" | "months" | "room_id" | "transition"> => ({
  name: "", dob: "", active: true, slots: [0, 1, 2, 3, 4].map((weekday) => ({ weekday, start: "08:00", end: "17:00" })),
  enrolled_from: null, enrolled_until: null, room_override_id: null, lead_id: null, notes: null,
});

export default function Children() {
  const [rows, setRows] = useState<Child[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [moves, setMoves] = useState<Move[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [edit, setEdit] = useState<(Partial<Child> & ReturnType<typeof blank>) | null>(null);
  const [msg, setMsg] = useState("");
  const load = () => {
    api<Child[]>("/api/children").then(setRows);
    api<Move[]>("/api/children/transitions").then(setMoves);
    api<Summary>("/api/children/summary").then(setSummary);
  };
  useEffect(() => {
    load();
    api<{ rooms: Room[] }>("/api/rooms").then((r) => setRooms(r.rooms));
  }, []);
  const roomName = (id: number | null) => rooms.find((r) => r.id === id)?.name ?? "not in a room";

  async function save() {
    if (!edit) return;
    try {
      const body = { ...edit, enrolled_from: edit.enrolled_from || null, enrolled_until: edit.enrolled_until || null };
      if (edit.id) await api(`/api/children/${edit.id}`, "PUT", body);
      else await api("/api/children", "POST", body);
      setEdit(null);
      setMsg("Saved.");
      load();
    } catch (e) { setMsg((e as Error).message); }
  }
  const setSlot = (weekday: number, on: boolean, key?: "start" | "end", v?: string) => {
    if (!edit) return;
    const others = edit.slots.filter((s) => s.weekday !== weekday);
    const cur = edit.slots.find((s) => s.weekday === weekday);
    if (!on) return setEdit({ ...edit, slots: others });
    const next = { weekday, start: cur?.start ?? "08:00", end: cur?.end ?? "17:00" };
    if (key && v) next[key] = v;
    setEdit({ ...edit, slots: [...others, next].sort((a, b) => a.weekday - b.weekday) });
  };

  return (
    <section>
      <h2>Children and fixed schedules</h2>
      <p className="ok">{msg}</p>
      {summary && (
        <p>
          {summary.enrolled} enrolled of {summary.capacity} licensed. Today:{" "}
          {summary.rooms.map((r) => `${r.room} ${r.peak_children}/${r.capacity}`).join(", ")}
          {summary.warnings.map((w) => <span key={w} className="error"> {w}.</span>)}
        </p>
      )}
      <h3>Room moves coming up</h3>
      {moves.length === 0 ? <p>No one changes room in the next 120 days.</p> : (
        <table>
          <thead><tr><th>Child</th><th>Date</th><th>From</th><th>To</th></tr></thead>
          <tbody>{moves.map((m) => <tr key={m.child_id}><td>{m.name}</td><td>{m.date}</td><td>{m.from}</td><td>{m.to}</td></tr>)}</tbody>
        </table>
      )}
      <h3>All children</h3>
      <button onClick={() => setEdit(blank())}>Add a child</button>
      <table>
        <thead><tr><th>Name</th><th>Age (months)</th><th>Room</th><th>Days</th><th /></tr></thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id}>
              <td>{c.name}</td><td>{c.months}</td>
              <td>{roomName(c.room_id)} {c.transition && <Badge status="pending" text="transition group" />}</td>
              <td>{c.slots.map((s) => `${DAYS[s.weekday]} ${s.start}-${s.end}`).join(", ")}</td>
              <td><button onClick={() => setEdit({ ...c })}>Edit</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {edit && (
        <div className="panel">
          <h3>{edit.id ? "Edit child" : "New child"}</h3>
          <label>Name <input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>{" "}
          <label>Date of birth <input type="date" value={edit.dob} onChange={(e) => setEdit({ ...edit, dob: e.target.value })} /></label>{" "}
          <label>Starts <input type="date" value={edit.enrolled_from ?? ""} onChange={(e) => setEdit({ ...edit, enrolled_from: e.target.value })} /></label>{" "}
          <label>Leaves <input type="date" value={edit.enrolled_until ?? ""} onChange={(e) => setEdit({ ...edit, enrolled_until: e.target.value })} /></label>{" "}
          <label>Room override{" "}
            <select aria-label="Room" value={edit.room_override_id ?? ""} onChange={(e) => setEdit({ ...edit, room_override_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">By age</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>
          <h4>Weekly schedule</h4>
          {DAYS.slice(0, 5).map((d, n) => {
            const s = edit.slots.find((x) => x.weekday === n);
            return (
              <div key={d}>
                <label><input type="checkbox" checked={!!s} onChange={(e) => setSlot(n, e.target.checked)} /> {d}</label>{" "}
                {s && <><input type="time" aria-label={`${d} start time`} value={s.start} onChange={(e) => setSlot(n, true, "start", e.target.value)} /> to <input type="time" aria-label={`${d} end time`} value={s.end} onChange={(e) => setSlot(n, true, "end", e.target.value)} /></>}
              </div>
            );
          })}
          <label><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} /> Currently enrolled</label>
          <p><button onClick={save}>Save</button> <button onClick={() => setEdit(null)}>Cancel</button></p>
        </div>
      )}
    </section>
  );
}
