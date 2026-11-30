import { useCallback, useEffect, useRef, useState } from "react";

type Person = { user_id: number; name: string; clocked_in: boolean };
type Result = { name: string; action: "in" | "out"; at: string; worked_today_minutes: number };

const KEY = "kiosk_token";

async function call<T>(path: string, token: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", "X-Kiosk-Token": token },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const d = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof d.detail === "string" ? d.detail : res.statusText);
  }
  return res.json();
}

const hm = (mins: number) => `${Math.floor(mins / 60)}h ${Math.round(mins % 60)}m`;

export default function Kiosk() {
  const [token, setToken] = useState(() => localStorage.getItem(KEY) ?? "");
  const [draft, setDraft] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [who, setWho] = useState<Person | null>(null);
  const [pin, setPin] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [clock, setClock] = useState(new Date());
  const idle = useRef<number | undefined>(undefined);
  const scan = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    if (!token) return;
    call<Person[]>("/api/kiosk/staff", token).then(setPeople).catch((e) => {
      setError((e as Error).message);
      if ((e as Error).message.includes("not set up")) { localStorage.removeItem(KEY); setToken(""); }
    });
  }, [token]);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  useEffect(() => { const t = setInterval(() => setClock(new Date()), 1000); return () => clearInterval(t); }, []);

  const reset = useCallback(() => { setWho(null); setPin(""); setResult(null); setError(""); load(); scan.current?.focus(); }, [load]);
  useEffect(() => {  // back to the start after 30 seconds of nothing
    window.clearTimeout(idle.current);
    if (who || result) idle.current = window.setTimeout(reset, result ? 6000 : 30000);
    return () => window.clearTimeout(idle.current);
  }, [who, pin, result, reset]);

  async function submit(body: unknown) {
    setError("");
    try { setResult(await call<Result>("/api/kiosk/punch", token, body)); setWho(null); setPin(""); }
    catch (e) { setError((e as Error).message); setPin(""); }
  }

  if (!token)
    return (
      <main className="kiosk"><section>
        <h1>Set up this tablet</h1>
        <p>The director creates a tablet code under Time clock, then types it here once.</p>
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Tablet code" />
        <button onClick={() => { localStorage.setItem(KEY, draft.trim()); setToken(draft.trim()); }}>Save</button>
        <p className="error">{error}</p>
      </section></main>
    );

  if (result)
    return (
      <main className="kiosk"><section className={`kiosk-result ${result.action}`}>
        <h1>{result.action === "in" ? "Clocked IN" : "Clocked OUT"}</h1>
        <h2>{result.name}</h2>
        <p>{new Date(result.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}. Worked today: {hm(result.worked_today_minutes)}</p>
        <button onClick={reset}>Done</button>
      </section></main>
    );

  if (who)
    return (
      <main className="kiosk"><section>
        <h1>{who.name}</h1>
        <p>{who.clocked_in ? "You are clocked in. Enter your PIN to clock out." : "Enter your PIN to clock in."}</p>
        <div className="pin">{"●".repeat(pin.length) || " "}</div>
        <div className="pad">
          {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => <button key={d} onClick={() => pin.length < 6 && setPin(pin + d)}>{d}</button>)}
          <button onClick={() => setPin("")}>Clear</button>
          <button onClick={() => pin.length < 6 && setPin(pin + "0")}>0</button>
          <button disabled={pin.length < 4} onClick={() => submit({ user_id: who.user_id, pin })}>{who.clocked_in ? "Clock out" : "Clock in"}</button>
        </div>
        <p className="error">{error}</p>
        <button onClick={reset}>Back</button>
      </section></main>
    );

  return (
    <main className="kiosk"><section>
      <h1>{clock.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })} <small>{clock.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" })}</small></h1>
      <p>Tap your name. Clock out for a break and clock in again when you are back.</p>
      <input ref={scan} className="scan" placeholder="Or scan your badge here" autoFocus
        onKeyDown={(e) => { if (e.key === "Enter") { const v = e.currentTarget.value.trim(); e.currentTarget.value = ""; if (v) submit({ badge: v }); } }} />
      <p className="error">{error}</p>
      <div className="names">
        {people.map((p) => (
          <button key={p.user_id} className={p.clocked_in ? "in" : ""} onClick={() => { setError(""); setWho(p); }}>
            {p.name}<br /><small>{p.clocked_in ? "In" : "Out"}</small>
          </button>
        ))}
      </div>
    </section></main>
  );
}
