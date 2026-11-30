import { useEffect, useState } from "react";
import { api, DAYS, Room, User } from "./api";

type Pattern = { name: string; start: string; paid_hours: number; ends?: string; unpaid_break_minutes?: number };
type Combo = { id: number; room_ids: number[]; weekdays: number[]; start_time: string; end_time: string };

export function ShiftPatterns({ user }: { user: User }) {
  const [rows, setRows] = useState<Pattern[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const canEdit = ["admin", "director"].includes(user.role);
  const load = () => api<Pattern[]>("/api/shift-patterns").then(setRows);
  useEffect(() => { load(); }, []);
  const upd = (i: number, k: keyof Pattern, v: string | number) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  async function save() {
    setErr(""); setMsg("");
    try {
      const out = await api<Pattern[]>("/api/shift-patterns", "PUT", rows.map((r) => ({ name: r.name, start: r.start, paid_hours: Number(r.paid_hours) })));
      setRows(out);
      setMsg("Saved. The next time you press Build schedule it uses these patterns.");
    } catch (e) { setErr((e as Error).message); }
  }
  return (
    <section>
      <h2>Shift patterns</h2>
      <p>The scheduler builds weeks from these. Add, change or remove any of them at any time. A shift longer than 5 paid hours gets an unpaid break added after the paid hours.</p>
      <table>
        <thead><tr><th>Name</th><th>Starts</th><th>Paid hours</th><th>Ends (with break)</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td><input aria-label={`Name ${i + 1}`} value={r.name} disabled={!canEdit} onChange={(e) => upd(i, "name", e.target.value)} /></td>
              <td><input aria-label={`Start ${i + 1}`} type="time" step={1800} value={r.start} disabled={!canEdit} onChange={(e) => upd(i, "start", e.target.value)} /></td>
              <td><input aria-label={`Paid hours ${i + 1}`} type="number" min={1} max={10} step={0.5} value={r.paid_hours} disabled={!canEdit} onChange={(e) => upd(i, "paid_hours", e.target.value)} /></td>
              <td>{r.ends ?? "after saving"}{r.unpaid_break_minutes ? ` (includes ${r.unpaid_break_minutes} min unpaid break)` : ""}</td>
              <td>{canEdit && <button onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {canEdit && <p><button onClick={() => setRows([...rows, { name: "New pattern", start: "07:00", paid_hours: 8 }])}>Add a pattern</button> <button onClick={save}>Save patterns</button></p>}
      <p className="ok">{msg}</p><p className="error">{err}</p>
    </section>
  );
}

export function RoomCombining({ user }: { user: User }) {
  const [combos, setCombos] = useState<Combo[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [draft, setDraft] = useState<{ room_ids: number[]; weekdays: number[]; start_time: string; end_time: string }>({ room_ids: [], weekdays: [0, 1, 2, 3, 4], start_time: "06:30", end_time: "08:00" });
  const [err, setErr] = useState("");
  const canEdit = ["admin", "director"].includes(user.role);
  const load = () => api<Combo[]>("/api/room-combinations").then(setCombos).catch(() => undefined);
  useEffect(() => { load(); api<{ rooms: Room[] }>("/api/rooms").then((r) => setRooms(r.rooms)); }, []);
  const name = (id: number) => rooms.find((r) => r.id === id)?.name ?? id;
  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  async function add() {
    setErr("");
    try { await api("/api/room-combinations", "POST", draft); load(); } catch (e) { setErr((e as Error).message); }
  }
  return (
    <section>
      <h2>Combining rooms</h2>
      <p>Rooms can be combined at set times, for example early morning and late afternoon. Children of different ages can be together. While rooms are combined, the youngest child present sets the ratio for the whole group, and a teacher from any of the combined rooms counts toward it.</p>
      {combos.length === 0 ? <p>No rooms are combined.</p> : (
        <ul>
          {combos.map((c) => (
            <li key={c.id}>
              {c.room_ids.map(name).join(" + ")}: {c.weekdays.map((d) => DAYS[d]).join(", ")} {c.start_time}-{c.end_time}{" "}
              {canEdit && <button onClick={async () => { await api(`/api/room-combinations/${c.id}`, "DELETE"); load(); }}>Remove</button>}
            </li>
          ))}
        </ul>
      )}
      {canEdit && (
        <div className="panel">
          <h3>Add a combination</h3>
          <div>{rooms.map((r) => <label key={r.id}><input type="checkbox" checked={draft.room_ids.includes(r.id)} onChange={() => setDraft({ ...draft, room_ids: toggle(draft.room_ids, r.id) })} /> {r.name} </label>)}</div>
          <div>{DAYS.slice(0, 5).map((d, n) => <label key={d}><input type="checkbox" checked={draft.weekdays.includes(n)} onChange={() => setDraft({ ...draft, weekdays: toggle(draft.weekdays, n) })} /> {d} </label>)}</div>
          <label>From <input type="time" value={draft.start_time} onChange={(e) => setDraft({ ...draft, start_time: e.target.value })} /></label>{" "}
          <label>To <input type="time" value={draft.end_time} onChange={(e) => setDraft({ ...draft, end_time: e.target.value })} /></label>{" "}
          <button onClick={add}>Add</button>
          <p className="error">{err}</p>
          <p>Please confirm with Iowa HHS that mixed-age groups are allowed at those times and which ratio they require.</p>
        </div>
      )}
    </section>
  );
}
