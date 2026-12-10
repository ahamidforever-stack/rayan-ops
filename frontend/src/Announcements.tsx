import { FormEvent, useEffect, useState } from "react";
import { api, Room, uploadForm, User } from "./api";

type Row = { id: number; title: string; body: string; audience: string; by: string; created_at: string; photos: number[]; photos_hidden_consent_withdrawn: boolean; voided: boolean };
type Kid = { child_id: number; name: string; room_id: number | null };

export default function Announcements({ user }: { user: User }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [kids, setKids] = useState<Kid[]>([]);
  const [title, setTitle] = useState(""); const [body, setBody] = useState(""); const [room, setRoom] = useState("");
  const [files, setFiles] = useState<File[]>([]); const [shown, setShown] = useState<number[]>([]);
  const [urgent, setUrgent] = useState(false);
  const [error, setError] = useState(""); const [note, setNote] = useState(""); const [busy, setBusy] = useState(false);
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const load = () => api<Row[]>("/api/announcements").then(setRows).catch((e) => setError((e as Error).message));
  useEffect(() => {
    load();
    api<{ rooms: Room[] }>("/api/rooms").then((r) => setRooms(r.rooms));
    api<{ children: Kid[] }>("/api/care/day").then((r) => setKids(r.children));
  }, []);
  const visibleKids = kids.filter((k) => room === "" || String(k.room_id) === room);
  async function send(e: FormEvent) {
    e.preventDefault(); setError(""); setNote(""); setBusy(true);
    try {
      await uploadForm("/api/announcements", { title, body, ...(room ? { room_id: room } : {}), children_shown: shown.join(","), ...(urgent ? { urgent: "true" } : {}) }, files);
      setTitle(""); setBody(""); setFiles([]); setShown([]); setUrgent(false); setNote("Announcement sent to families."); load();
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  }
  async function takeDown(id: number) {
    setError("");
    try { await api(`/api/announcements/${id}/void`, "POST"); setNote("Announcement taken down."); load(); } catch (err) { setError((err as Error).message); }
  }
  return (
    <section aria-label="Announcements">
      <h2>Announcements</h2>
      <p>Send a notice to every family or to one room. Photos of a child can only be added when that child's family has agreed to photos. To share a photo of one child with their own family only, use Daily care.</p>
      <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
      <form onSubmit={send} className="stack">
        <label>Title<input value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} required /></label>
        <label>Message<textarea value={body} maxLength={2000} rows={4} onChange={(e) => setBody(e.target.value)} required /></label>
        <label>Send to
          <select value={room} onChange={(e) => { setRoom(e.target.value); setShown([]); }}>
            <option value="">Every family</option>
            {rooms.map((r) => <option key={r.id} value={r.id}>{r.name} families</option>)}
          </select>
        </label>
        <label>Photos (optional)<input type="file" accept="image/*" multiple onChange={(e) => setFiles(Array.from(e.target.files ?? []))} /></label>
        {files.length > 0 && (
          <fieldset>
            <legend>Which children are in these photos?</legend>
            {visibleKids.length === 0 && <p><small>Only children checked in today can be chosen.</small></p>}
            {visibleKids.map((k) => (
              <label key={k.child_id}><input type="checkbox" checked={shown.includes(k.child_id)} onChange={(e) => setShown(e.target.checked ? [...shown, k.child_id] : shown.filter((x) => x !== k.child_id))} /> {k.name}</label>
            ))}
            <p><small>Every child you choose must have photo consent on file, or the announcement will not send.</small></p>
          </fieldset>
        )}
        {manager && <label><input type="checkbox" checked={urgent} onChange={(e) => setUrgent(e.target.checked)} /> Urgent closure or safety notice (alerts families at any hour)</label>}
        <button type="submit" disabled={busy}>Send announcement</button>
      </form>
      <h3>Recent announcements</h3>
      {rows.length === 0 ? <p>No announcements yet.</p> : (
        <ul className="plain">
          {rows.filter((r) => !r.voided).map((r) => (
            <li key={r.id}>
              <strong>{r.title}</strong> <small>to {r.audience} · {r.by} · {new Date(r.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</small>
              <p>{r.body}</p>
              {r.photos_hidden_consent_withdrawn && <p className="error">Photos are hidden from families because a family withdrew photo consent.</p>}
              <div>{r.photos.map((p) => <img key={p} src={`/api/announcements/photos/${p}`} alt="Announcement photo" style={{ height: 80, margin: 2 }} />)}</div>
              {(manager || r.by === user.name) && <button onClick={() => takeDown(r.id)}>Take down “{r.title}”</button>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
