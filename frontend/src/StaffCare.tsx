import { useCallback, useEffect, useState } from "react";
import { api, upload } from "./api";

type Kid = { child_id: number; name: string; room_id: number | null; entries: number; published: boolean; summary: string | null };
type Entry = { id: number; at: string; kind: string; detail: string | null; minutes: number | null };
type Photo = { id: number; caption: string | null };
type Day = { child: string; day: string; entries: Entry[]; summary: string | null; published: boolean; photo_consent: boolean; photos: Photo[] };
export type MyRooms = { room_ids: number[]; names: string[] };

const KINDS: [string, string][] = [["nap", "Nap"], ["diaper", "Diaper"], ["potty", "Potty"], ["bottle", "Bottle"], ["meal", "Meal"], ["mood", "Mood"], ["activity", "Activity"], ["note", "Note"]];
const LABEL = Object.fromEntries(KINDS) as Record<string, string>;
// One tap records these. Wording is plain so the family reads it as written.
const QUICK: Record<string, { text: string; detail?: string; minutes?: number }[]> = {
  nap: [30, 45, 60, 90, 120].map((m) => ({ text: `${m} min`, minutes: m })),
  diaper: ["Wet", "Dirty", "Wet and dirty", "Dry"].map((t) => ({ text: t, detail: t })),
  potty: ["Used the potty", "Accident", "Tried, no result"].map((t) => ({ text: t, detail: t })),
  bottle: ["2 oz", "3 oz", "4 oz", "5 oz", "6 oz", "8 oz"].map((t) => ({ text: t, detail: t })),
  meal: ["Ate all", "Ate most", "Ate some", "Ate a little", "Did not eat"].map((t) => ({ text: t, detail: t })),
  mood: ["Happy", "Calm", "Tired", "Fussy", "Sad"].map((t) => ({ text: t, detail: t })),
};
const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

function ChildPage({ kid, onBack, onChanged }: { kid: Kid; onBack: () => void; onChanged: () => void }) {
  const [day, setDay] = useState<Day | null>(null);
  const [summary, setSummary] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<Day>(`/api/care/children/${kid.child_id}`).then((d) => { setDay(d); setSummary(d.summary ?? ""); }).catch((e) => setError((e as Error).message)), [kid.child_id]);
  useEffect(() => { load(); }, [load]);
  async function run(fn: () => Promise<unknown>, ok: string) {
    if (busy) return;
    setBusy(true); setError(""); setNote("");
    try { await fn(); setNote(ok); await load(); onChanged(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <section aria-label={`Day for ${kid.name}`}>
      <p><button className="secondary" onClick={onBack}>Back to the list</button></p>
      <h2>{kid.name}: today</h2>
      <p className="ok" role="status">{note}</p>
      <p className="error" role="alert">{error}</p>
      {day && (
        <>
          {day.entries.length === 0 ? <p>Nothing recorded yet.</p> : (
            <ul className="entries">
              {day.entries.map((e) => (
                <li key={e.id}>{time(e.at)} <strong>{LABEL[e.kind] ?? e.kind}</strong>{e.minutes ? ` ${e.minutes} min` : ""}{e.detail ? `: ${e.detail}` : ""}{" "}
                  {!day.published && <button className="secondary" disabled={busy} aria-label={`Remove ${LABEL[e.kind] ?? e.kind} entry at ${time(e.at)}`} onClick={() => run(() => api(`/api/care/entries/${e.id}/void`, "POST"), "Entry removed.")}>Remove</button>}
                </li>
              ))}
            </ul>
          )}
          <h3>Photos</h3>
          {!day.photo_consent && <p>This family has not agreed to photos, so none can be added. The office records consent.</p>}
          <div>{day.photos.map((p) => (
            <span key={p.id} className="thumb">
              <img src={`/api/care/photos/${p.id}`} alt={p.caption ?? `Photo of ${kid.name}`} />
              {!day.published && <button className="secondary" disabled={busy} aria-label={`Remove photo ${p.id}`} onClick={() => run(() => api(`/api/care/photos/${p.id}/void`, "POST"), "Photo removed.")}>Remove photo</button>}
            </span>
          ))}</div>
          {day.photo_consent && !day.published && (
            <p>
              <label className="filebtn">Add a photo of {kid.name} only
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) run(() => upload(`/api/care/children/${kid.child_id}/photos`, f), "Photo added."); }} />
              </label>
            </p>
          )}
          {!day.published ? (
            <div className="panel">
              <label>Short message to the family<br /><textarea rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} /></label>
              <button disabled={busy} onClick={() => run(() => api(`/api/care/children/${kid.child_id}/publish`, "POST", { summary: summary || null }), `Sent to ${kid.name}'s family.`)}>Send day to family</button>
            </div>
          ) : <p role="status">This day was sent to the family.{day.summary ? ` Message: ${day.summary}` : ""}</p>}
        </>
      )}
    </section>
  );
}

export default function StaffCare({ mine }: { mine: MyRooms }) {
  const [kids, setKids] = useState<Kid[]>([]);
  const [all, setAll] = useState(false);
  const [picked, setPicked] = useState<number[]>([]);
  const [kind, setKind] = useState("nap");
  const [text, setText] = useState("");
  const [open, setOpen] = useState<Kid | null>(null);
  const [note, setNote] = useState("");
  const [undo, setUndo] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<{ children: Kid[] }>("/api/care/day").then((d) => setKids(d.children)).catch((e) => setError((e as Error).message)), []);
  useEffect(() => { load(); }, [load]);

  const showAll = all || mine.room_ids.length === 0;
  const list = kids.filter((k) => showAll || (k.room_id !== null && mine.room_ids.includes(k.room_id)));
  const chosen = picked.filter((id) => list.some((k) => k.child_id === id));

  async function add(detail: string | null, minutes: number | null) {
    if (busy || chosen.length === 0) return;
    setBusy(true); setError(""); setNote(""); setUndo([]);
    try {
      const r = await api<{ added: number; entry_ids: number[]; skipped: { name: string; reason: string }[] }>("/api/care/bulk", "POST", { child_ids: chosen, kind, detail, minutes });
      setNote(`${LABEL[kind]} added for ${r.added} ${r.added === 1 ? "child" : "children"}.${r.skipped.length ? ` Skipped: ${r.skipped.map((x) => `${x.name} (${x.reason})`).join(", ")}.` : ""}`);
      setUndo(r.entry_ids); setText(""); load();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function undoLast() {
    setBusy(true); setError("");
    try { for (const id of undo) await api(`/api/care/entries/${id}/void`, "POST"); setNote("Undone."); setUndo([]); load(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  if (open) return <ChildPage kid={open} onBack={() => { setOpen(null); load(); }} onChanged={load} />;
  const quick = QUICK[kind];
  return (
    <section>
      <h2>Care</h2>
      {mine.names.length > 0 && <p><label><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Show every room</label></p>}
      {list.length === 0 && <p>No one is checked in yet. Use the Today tab first.</p>}
      {list.length > 0 && (
        <>
          <p>
            <button className="secondary" onClick={() => setPicked(chosen.length === list.length ? [] : list.map((k) => k.child_id))}>{chosen.length === list.length ? "Select none" : "Select everyone"}</button>{" "}
            <strong>{chosen.length}</strong> selected
          </p>
          <ul className="kids">
            {list.map((k) => (
              <li key={k.child_id} className={`kid ${chosen.includes(k.child_id) ? "picked" : ""}`}>
                <label className="pick"><input type="checkbox" checked={chosen.includes(k.child_id)} onChange={(e) => setPicked(e.target.checked ? [...picked, k.child_id] : picked.filter((x) => x !== k.child_id))} aria-label={`Select ${k.name}`} /> <strong>{k.name}</strong></label>{" "}
                <small>{k.entries} {k.entries === 1 ? "entry" : "entries"}{k.published ? ", sent" : ""}</small>
                <div className="kidact"><button className="secondary" onClick={() => { setOpen(k); setNote(""); setError(""); }}>Open {k.name}</button></div>
              </li>
            ))}
          </ul>
          <div className="panel" role="group" aria-label="Record for the selected children">
            <strong>Record for the selected children</strong>
            <div className="chips" role="radiogroup" aria-label="What happened">
              {KINDS.map(([k, l]) => <button key={k} role="radio" aria-checked={kind === k} className={kind === k ? "chip on" : "chip"} onClick={() => { setKind(k); setText(""); }}>{l}</button>)}
            </div>
            {quick && (
              <div className="chips" aria-label={`${LABEL[kind]} choices`}>
                {quick.map((q) => <button key={q.text} className="big" disabled={busy || chosen.length === 0} onClick={() => add(q.detail ?? null, q.minutes ?? null)}>{q.text}</button>)}
              </div>
            )}
            {!quick && (
              <div>
                <label>{LABEL[kind]}<br /><input value={text} maxLength={300} onChange={(e) => setText(e.target.value)} placeholder={kind === "note" ? "What should the family know?" : "What did they do?"} /></label>
                <button disabled={busy || chosen.length === 0 || !text.trim()} onClick={() => add(text.trim(), null)}>Add {LABEL[kind].toLowerCase()}</button>
              </div>
            )}
            {chosen.length === 0 && <p><small>Tick one or more children first.</small></p>}
          </div>
        </>
      )}
      <p className="ok" role="status">{note}{undo.length > 0 && <> <button className="secondary" onClick={undoLast} disabled={busy}>Undo</button></>}</p>
      <p className="error" role="alert">{error}</p>
      <p><small>Never write another child's name in a family's note. Photos show one child only and need the family's photo consent.</small></p>
    </section>
  );
}
