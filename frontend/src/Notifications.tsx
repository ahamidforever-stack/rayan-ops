import { useEffect, useState } from "react";
import { api } from "./api";

type State = { available: boolean; public_key: string; devices: number; prefs: Record<string, boolean>; kinds: Record<string, string>; locked: string[]; test_mode: boolean };

function keyBytes(b64: string): Uint8Array<ArrayBuffer> {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}
const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

/** Parents choose which notifications they get on this phone. */
export default function Notifications({ staff = false }: { staff?: boolean }) {
  const base = staff ? "/api/staff-app" : "/api/parent";
  const [st, setSt] = useState<State | null>(null);
  const [here, setHere] = useState(false);
  const [note, setNote] = useState(""); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const load = () => api<State>(`${base}/push`).then(setSt).catch((e) => setError((e as Error).message));
  useEffect(() => {
    load();
    if (supported()) navigator.serviceWorker.getRegistration().then((r) => r?.pushManager.getSubscription()).then((s) => setHere(!!s)).catch(() => undefined);
  }, []);
  if (!st) return null;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  async function turnOn() {
    if (!st) return;
    setError(""); setNote(""); setBusy(true);
    try {
      if (!supported()) throw new Error(ios ? "On iPhone, first add this app to your Home Screen, then open it from there." : "This browser cannot show notifications.");
      if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications are blocked. You can allow them in your phone's settings for this app.");
      const reg = (await navigator.serviceWorker.getRegistration()) ?? (await navigator.serviceWorker.register("/sw.js"));
      await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(st.public_key) }));
      const j = sub.toJSON();
      await api(`${base}/push/subscribe`, "POST", { endpoint: j.endpoint, p256dh: j.keys?.p256dh, auth: j.keys?.auth });
      setHere(true); setNote("Notifications are on for this phone."); load();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }
  async function turnOff() {
    setError(""); setNote(""); setBusy(true);
    try {
      const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
      if (sub) { await api(`${base}/push/unsubscribe`, "POST", { endpoint: sub.endpoint }); await sub.unsubscribe(); }
      setHere(false); setNote("Notifications are off for this phone."); load();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }
  async function pref(kind: string, on: boolean) {
    setError("");
    try { await api(`${base}/push/preferences`, "PUT", { prefs: { [kind]: on } }); load(); } catch (e) { setError((e as Error).message); }
  }
  async function test() {
    setError(""); setNote("");
    try { const r = await api<{ note: string }>(`${base}/push/test`, "POST"); setNote(r.note); } catch (e) { setError((e as Error).message); }
  }
  return (
    <section aria-label="Notifications">
      <h2>Notifications</h2>
      {!st.available ? <p>Notifications are not turned on at the center yet.</p> : (
        <>
          <p>{staff ? "Get a short alert on this phone. Alerts never show names, rooms, times or message words. Open the app to read the details." : "Get a short alert on this phone. Alerts never show your child's name, amounts or message words. Open the app to read the details."}</p>
          <p className="ok" role="status">{note}</p><p className="error" role="alert">{error}</p>
          {here ? <button onClick={turnOff} disabled={busy}>Turn off notifications on this phone</button> : <button onClick={turnOn} disabled={busy}>Turn on notifications</button>}
          {here && <button onClick={test}>Send me a test</button>}
          {!here && ios && <p><small>On iPhone this works after you add the app to your Home Screen and open it from there.</small></p>}
          <fieldset>
            <legend>Tell me about</legend>
            {Object.entries(st.kinds).map(([k, label]) => (
              <label key={k} style={{ display: "block" }}>
                <input type="checkbox" checked={st.prefs[k]} disabled={st.locked.includes(k)} onChange={(e) => pref(k, e.target.checked)} /> {label}{st.locked.includes(k) ? " (always on)" : ""}
              </label>
            ))}
          </fieldset>
        </>
      )}
    </section>
  );
}
