import { FormEvent, useEffect, useState } from "react";
import { api, User } from "./api";

type ChildLite = { id: number; name: string };
type Guardian = {
  id: number; name: string; email: string | null; phone: string | null; has_portal: boolean; active: boolean;
  children: { child_id: number; name: string; relationship: string; is_primary: boolean; can_pickup: boolean }[];
};
type Pickup = { kind: "guardian" | "authorized"; id: number; name: string; relationship: string };

function useChildren() {
  const [kids, setKids] = useState<ChildLite[]>([]);
  useEffect(() => { api<ChildLite[]>("/api/children").then((r) => setKids(r)).catch(() => undefined); }, []);
  return kids;
}

/** Guardians, who may pick up, and parent portal invitations. */
export function Families() {
  const kids = useChildren();
  const [childId, setChildId] = useState<number | "">("");
  const [gs, setGs] = useState<Guardian[]>([]);
  const [pickups, setPickups] = useState<Pickup[]>([]);
  const [name, setName] = useState(""); const [email, setEmail] = useState(""); const [phone, setPhone] = useState("");
  const [canPickup, setCanPickup] = useState(true);
  const [pName, setPName] = useState(""); const [pRel, setPRel] = useState("");
  const [link, setLink] = useState("");
  const [error, setError] = useState(""); const [note, setNote] = useState("");
  const load = () => {
    if (childId === "") { setGs([]); setPickups([]); return; }
    api<Guardian[]>(`/api/families/guardians?child_id=${childId}`).then(setGs).catch((e) => setError((e as Error).message));
    api<Pickup[]>(`/api/families/children/${childId}/pickups`).then(setPickups).catch(() => undefined);
  };
  useEffect(load, [childId]);
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setError(""); setNote(""); setLink("");
    try { await fn(); setNote(ok); load(); } catch (e) { setError((e as Error).message); }
  };
  async function addGuardian(e: FormEvent) {
    e.preventDefault();
    await run(() => api("/api/families/guardians", "POST", { name, email: email || undefined, phone: phone || undefined, links: [{ child_id: childId, can_pickup: canPickup }] }), "Parent added.");
    setName(""); setEmail(""); setPhone("");
  }
  async function invite(g: Guardian) {
    setError(""); setNote(""); setLink("");
    try {
      const r = await api<{ setup_path: string; valid_days: number }>(`/api/families/guardians/${g.id}/portal-invite`, "POST");
      setLink(`${window.location.origin}${r.setup_path}`); setNote(`Link for ${g.name} (works once, valid ${r.valid_days} days). Give it to the parent.`); load();
    } catch (e) { setError((e as Error).message); }
  }
  async function addPickup(e: FormEvent) {
    e.preventDefault();
    await run(() => api(`/api/families/children/${childId}/pickups`, "POST", { name: pName, relationship: pRel || "other" }), "Pickup person added.");
    setPName(""); setPRel("");
  }
  return (
    <section>
      <h2>Families and pickup people</h2>
      <label>Child{" "}
        <select value={childId} onChange={(e) => setChildId(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Choose a child</option>
          {kids.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
        </select>
      </label>
      <p className="ok" role="status">{note}</p>
      {link && <p><code>{link}</code></p>}
      <p className="error" role="alert">{error}</p>
      {childId !== "" && (
        <>
          <h3>Parents and guardians</h3>
          <table aria-label="Parents and guardians">
            <thead><tr><th>Name</th><th>Email</th><th>May pick up</th><th>Portal</th><th /></tr></thead>
            <tbody>
              {gs.map((g) => {
                const l = g.children.find((c) => c.child_id === childId);
                return (
                  <tr key={g.id}>
                    <td>{g.name}</td><td>{g.email}</td><td>{l?.can_pickup ? "Yes" : "No"}</td>
                    <td>{g.has_portal ? "Has an account" : "No account"}</td>
                    <td><button onClick={() => invite(g)}>{g.has_portal ? "New sign-in link" : "Create portal account"} for {g.name}</button>{" "}
                      <button onClick={() => run(() => api(`/api/families/guardians/${g.id}/children/${childId}`, "DELETE"), "Removed from this child.")}>Remove</button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <form onSubmit={addGuardian}>
            <input placeholder="Parent name" value={name} onChange={(e) => setName(e.target.value)} required />{" "}
            <input placeholder="Email (their sign-in)" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />{" "}
            <input placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />{" "}
            <label><input type="checkbox" checked={canPickup} onChange={(e) => setCanPickup(e.target.checked)} /> May pick up</label>{" "}
            <button>Add parent</button>
          </form>
          <h3>Pickup list</h3>
          <p><small>Everyone who may collect this child, including the parents above.</small></p>
          <ul>
            {pickups.map((p) => (
              <li key={`${p.kind}${p.id}`}>{p.name} ({p.relationship}){" "}
                {p.kind === "authorized" && <button onClick={() => run(() => api(`/api/families/children/${childId}/pickups/${p.id}`, "DELETE"), "Pickup person removed.")}>Remove {p.name}</button>}
              </li>
            ))}
          </ul>
          <form onSubmit={addPickup}>
            <input placeholder="Pickup person's name" value={pName} onChange={(e) => setPName(e.target.value)} required />{" "}
            <input placeholder="Relationship" value={pRel} onChange={(e) => setPRel(e.target.value)} />{" "}
            <button>Add pickup person</button>
          </form>
        </>
      )}
    </section>
  );
}

type Rec = {
  exists: boolean; allergies?: string | null; medications?: string | null; conditions?: string | null; dietary?: string | null;
  special_instructions?: string | null; physician_name?: string | null; physician_phone?: string | null;
  physical_date?: string | null; immunizations?: { name: string; date: string | null }[]; immunizations_complete?: boolean; needs_review?: boolean;
};
type Review = { child_id: number; name: string; issues: string[] };
type Cg = { id: number; user_id: number; name: string; kind: string; start_date: string; end_date: string | null };
const ISSUE: Record<string, string> = {
  no_record: "No record yet", physical_missing: "No physical date", physical_overdue: "Physical overdue",
  immunizations_incomplete: "Immunizations incomplete", parent_update_to_review: "Parent update to review",
};
const FIELDS: [keyof Rec, string][] = [
  ["allergies", "Allergies"], ["medications", "Medications"], ["conditions", "Medical conditions"], ["dietary", "Diet"],
  ["special_instructions", "Special instructions"], ["physician_name", "Physician"], ["physician_phone", "Physician phone"],
];

/** Health records, what needs attention, and infant primary caregivers. Managers only. */
export function HealthCare({ user }: { user: User }) {
  const kids = useChildren();
  const [childId, setChildId] = useState<number | "">("");
  const [rec, setRec] = useState<Rec | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [vax, setVax] = useState(""); const [vaxDone, setVaxDone] = useState(false); const [physical, setPhysical] = useState("");
  const [review, setReview] = useState<Review[]>([]);
  const [gaps, setGaps] = useState<{ child_id: number; name: string }[]>([]);
  const [cgs, setCgs] = useState<Cg[]>([]);
  const [teachers, setTeachers] = useState<{ user_id: number; name: string }[]>([]);
  const [teacher, setTeacher] = useState(""); const [kind, setKind] = useState("primary");
  const [error, setError] = useState(""); const [note, setNote] = useState("");
  void user;
  const loadLists = () => {
    api<Review[]>("/api/health/review").then(setReview).catch(() => undefined);
    api<{ child_id: number; name: string }[]>("/api/health/caregivers/gaps").then(setGaps).catch(() => undefined);
  };
  useEffect(() => {
    loadLists();
    api<{ user_id: number; name: string; role: string; active: boolean }[]>("/api/staff").then((s) => setTeachers(s.filter((x) => x.active && ["teacher", "substitute"].includes(x.role)).map((x) => ({ user_id: x.user_id, name: x.name })))).catch(() => undefined);
  }, []);
  const loadChild = () => {
    if (childId === "") { setRec(null); return; }
    api<Rec>(`/api/health/children/${childId}`).then((r) => {
      setRec(r);
      setForm(Object.fromEntries(FIELDS.map(([k]) => [k, String(r[k] ?? "")])));
      setPhysical(r.physical_date ?? ""); setVax((r.immunizations ?? []).map((i) => `${i.name}${i.date ? ` ${i.date}` : ""}`).join("\n")); setVaxDone(!!r.immunizations_complete);
    }).catch((e) => setError((e as Error).message));
    api<Cg[]>(`/api/health/children/${childId}/caregivers`).then(setCgs).catch(() => undefined);
  };
  useEffect(loadChild, [childId]);
  async function save(e: FormEvent) {
    e.preventDefault(); setError(""); setNote("");
    const immunizations = vax.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
      const m = l.match(/^(.*?)(?:\s+(\d{4}-\d{2}-\d{2}))?$/);
      return { name: (m?.[1] ?? l).trim(), date: m?.[2] ?? null };
    });
    try {
      await api(`/api/health/children/${childId}`, "PUT", { ...form, physical_date: physical || null, immunizations, immunizations_complete: vaxDone });
      setNote("Saved."); loadChild(); loadLists();
    } catch (err) { setError((err as Error).message); }
  }
  async function assign() {
    setError(""); setNote("");
    try { await api(`/api/health/children/${childId}/caregivers`, "POST", { user_id: Number(teacher), kind }); setNote("Caregiver assigned."); loadChild(); loadLists(); }
    catch (err) { setError((err as Error).message); }
  }
  async function endCg(c: Cg) {
    try { await api(`/api/health/caregivers/${c.id}/end`, "POST", {}); loadChild(); loadLists(); } catch (err) { setError((err as Error).message); }
  }
  return (
    <section>
      <h2>Health records and primary caregivers</h2>
      <p><small>Health details are private. They are never emailed or written to the activity log. Teachers see only allergies and diet.</small></p>
      <h3>Needs attention</h3>
      {review.length === 0 && gaps.length === 0 && <p>Nothing needs attention.</p>}
      <ul>
        {review.map((r) => <li key={`r${r.child_id}`}><button onClick={() => setChildId(r.child_id)}>{r.name}</button>: {r.issues.map((i) => ISSUE[i] ?? i).join(", ")}</li>)}
        {gaps.map((g) => <li key={`g${g.child_id}`}><button onClick={() => setChildId(g.child_id)}>{g.name}</button>: no primary caregiver</li>)}
      </ul>
      <label>Child{" "}
        <select value={childId} onChange={(e) => setChildId(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Choose a child</option>
          {kids.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
        </select>
      </label>
      <p className="ok" role="status">{note}</p>
      <p className="error" role="alert">{error}</p>
      {childId !== "" && rec && (
        <>
          {rec.needs_review && <p className="badge bad">A parent changed this record. Check it and save to confirm.</p>}
          <form onSubmit={save}>
            {FIELDS.map(([k, lbl]) => (
              <div key={k}><label>{lbl}<br /><input style={{ width: "100%" }} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label></div>
            ))}
            <div><label>Last physical<br /><input type="date" value={physical} onChange={(e) => setPhysical(e.target.value)} /></label></div>
            <div><label>Immunizations (one per line, optional date as YYYY-MM-DD)<br /><textarea rows={4} style={{ width: "100%" }} value={vax} onChange={(e) => setVax(e.target.value)} /></label></div>
            <div><label><input type="checkbox" checked={vaxDone} onChange={(e) => setVaxDone(e.target.checked)} /> Immunizations complete</label></div>
            <button>Save health record</button>
          </form>
          <h3>Caregivers</h3>
          <ul>{cgs.map((c) => <li key={c.id}>{c.name} ({c.kind}, since {c.start_date}) <button onClick={() => endCg(c)}>End {c.name}</button></li>)}</ul>
          <select aria-label="Teacher" value={teacher} onChange={(e) => setTeacher(e.target.value)}>
            <option value="">Choose a teacher</option>
            {teachers.map((t) => <option key={t.user_id} value={t.user_id}>{t.name}</option>)}
          </select>{" "}
          <select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}><option value="primary">Primary</option><option value="backup">Backup</option></select>{" "}
          <button onClick={assign} disabled={!teacher}>Assign caregiver</button>
        </>
      )}
    </section>
  );
}
