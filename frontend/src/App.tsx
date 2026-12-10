import { useEffect, useState } from "react";
import { api, Room, Template, User } from "./api";
import Announcements from "./Announcements";
import Attendance from "./Attendance";
import Children from "./Children";
import Billing from "./Billing";
import Contracts from "./Contracts";
import DailyCare from "./DailyCare";
import Incidents from "./Incidents";
import MessageOversight from "./MessageOversight";
import FamilyDesk from "./FamilyDesk";
import Meals from "./Meals";
import Safety from "./Safety";
import RoomTasks, { MyDay } from "./ClassroomTasks";
import Leads from "./Leads";
import HomeDashboard from "./Dashboard";
import { Families, HealthCare } from "./Families";
import Finance from "./Finance";
import Forecast from "./Forecast";
import Operations from "./Operations";
import Portal from "./Portal";
import StaffApp from "./StaffApp";
import Settings from "./Settings";
import { RateSheets, Tasks, Waitlist } from "./Manage";
import ReportsHub from "./Reports";
import MySchedule from "./MySchedule";
import { MyProfile, PendingRequests } from "./Requests";
import { Review, CalendarLink } from "./Review";
import Schedule from "./Schedule";
import { RoomCombining, ShiftPatterns } from "./Setup";
import Staff from "./Staff";
import TimeClock from "./TimeClock";
import Training from "./Training";

function Login({ onDone }: { onDone: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needCode, setNeedCode] = useState(false);
  const [setup, setSetup] = useState<{ secret: string } | null>(null);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const r = await api<{ needs_totp_setup: boolean }>("/api/auth/login", "POST", {
        email, password, totp_code: code || undefined,
      });
      if (r.needs_totp_setup) setSetup(await api("/api/auth/totp/setup", "POST"));
      else onDone();
    } catch (err) {
      if ((err as Error).message === "totp_required") setNeedCode(true);
      else setError((err as Error).message);
    }
  }

  async function confirm(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/api/auth/totp/confirm", "POST", { code });
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  if (setup)
    return (
      <main><section>
        <h2>Set up two-step sign-in</h2>
        <p>Add this key to your authenticator app, then enter the 6-digit code.</p>
        <p><code>{setup.secret}</code></p>
        <form onSubmit={confirm}>
          <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="6-digit code" inputMode="numeric" />
          <button>Confirm</button>
        </form>
        <p className="error">{error}</p>
      </section></main>
    );

  return (
    <main><section>
      <h2>Rayan Academy sign in</h2>
      <form onSubmit={submit}>
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" /><br />
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" /><br />
        {needCode && (
          <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="6-digit code" inputMode="numeric" />
        )}
        <button>Sign in</button>
      </form>
      <p className="error">{error}</p>
    </section></main>
  );
}

function Dashboard({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [rooms, setRooms] = useState<{ rooms: Room[]; total_capacity: number; licensed_capacity: number } | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [msg, setMsg] = useState("");
  const [tab, setTab] = useState<"home" | "dashboard" | "operations" | "settings" | "forecast" | "leads" | "tasks" | "waitlist" | "rates" | "reports" | "staff" | "training" | "requests" | "children" | "schedule" | "setup" | "timeclock" | "review" | "calendar" | "mine" | "me" | "myday" | "roomtasks" | "finance" | "attendance" | "families" | "health" | "contracts" | "billing" | "care" | "incidents" | "announce" | "oversight" | "familydesk" | "meals" | "safety">(["admin", "director", "office_assistant"].includes(user.role) ? "dashboard" : "home");
  const manager = ["admin", "director", "office_assistant"].includes(user.role);
  const floor = ["teacher", "substitute"].includes(user.role); // may run the check-in board
  const money = ["admin", "director"].includes(user.role); // revenue, payroll and costs: director and admin only

  const load = () => {
    api<typeof rooms>("/api/rooms").then(setRooms).catch(() => undefined);
    if (manager) api<Template[]>("/api/templates").then(setTemplates).catch(() => undefined);
  };
  useEffect(load, []);

  async function approve(t: Template) {
    try {
      await api(`/api/templates/${t.id}/approve`, "POST");
      setMsg(`Approved "${t.key}" (${t.language})`);
      load();
    } catch (err) {
      setMsg((err as Error).message);
    }
  }

  const [narrow, setNarrow] = useState(() => window.matchMedia("(max-width: 700px)").matches);
  useEffect(() => {
    const m = window.matchMedia("(max-width: 700px)");
    const f = () => setNarrow(m.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  const [full, setFull] = useState(() => { try { return sessionStorage.getItem("fullsite") === "1"; } catch { return false; } });
  if (floor && narrow && !full) {
    return <StaffApp user={user} onLogout={onLogout} fullSite={() => { try { sessionStorage.setItem("fullsite", "1"); } catch { /* ignore */ } setFull(true); }} />;
  }

  return (
    <>
      <header>
        <strong>Rayan Academy Operations</strong>
        <span>{user.name} ({user.role}) <button onClick={onLogout}>Sign out</button></span>
      </header>
      {!manager && (
        <nav>
          <button onClick={() => setTab("home")}>Home</button> <button onClick={() => setTab("myday")}>My day</button> <button onClick={() => setTab("mine")}>My schedule</button> <button onClick={() => setTab("me")}>My training and requests</button>{floor && <> <button onClick={() => setTab("attendance")}>Check-in</button> <button onClick={() => setTab("care")}>Daily care</button> <button onClick={() => setTab("incidents")}>Incidents</button> <button onClick={() => setTab("announce")}>Announcements</button> <button onClick={() => setTab("safety")}>Safety checks</button></>} {(floor || user.role === "cook") && <button onClick={() => setTab("meals")}>Meals</button>}
        </nav>
      )}
      {manager && (
        <nav>
          <button onClick={() => setTab("dashboard")}>Dashboard</button> <button onClick={() => setTab("attendance")}>Check-in</button> <button onClick={() => setTab("care")}>Daily care</button> <button onClick={() => setTab("incidents")}>Incidents</button> <button onClick={() => setTab("announce")}>Announcements</button> <button onClick={() => setTab("meals")}>Meals</button> <button onClick={() => setTab("safety")}>Safety checks</button> <button onClick={() => setTab("operations")}>Operations</button> <button onClick={() => setTab("roomtasks")}>Room tasks</button> {money && <button onClick={() => setTab("oversight")}>Family messages</button>} <button onClick={() => setTab("familydesk")}>Family desk</button> {money && <button onClick={() => setTab("finance")}>Finance</button>} {money && <button onClick={() => setTab("billing")}>Billing</button>} <button onClick={() => setTab("forecast")}>Forecast</button>{" "}
          <button onClick={() => setTab("leads")}>Leads</button>{" "}
          <button onClick={() => setTab("tasks")}>Tasks</button>{" "}
          <button onClick={() => setTab("waitlist")}>Waitlist</button>{" "}
          <button onClick={() => setTab("rates")}>Rate sheets</button>{" "}
          <button onClick={() => setTab("reports")}>Reports</button>{" "}
          <button onClick={() => setTab("children")}>Children</button>{" "}
          <button onClick={() => setTab("families")}>Families</button>{" "}
          <button onClick={() => setTab("contracts")}>Agreements</button>{" "}
          <button onClick={() => setTab("health")}>Health</button>{" "}
          <button onClick={() => setTab("schedule")}>Schedule</button>{" "}
          <button onClick={() => setTab("mine")}>My schedule</button>{" "}
          <button onClick={() => setTab("setup")}>Scheduling setup</button>{" "}
          <button onClick={() => setTab("timeclock")}>Time clock</button>{" "}
          <button onClick={() => setTab("review")}>Email review</button>{" "}
          <button onClick={() => setTab("calendar")}>My calendar link</button>{" "}
          <button onClick={() => setTab("staff")}>Staff</button>{" "}
          <button onClick={() => setTab("training")}>Training</button>{" "}
          <button onClick={() => setTab("requests")}>Requests</button>{" "}
          <button onClick={() => setTab("me")}>My profile</button>{" "}
          <button onClick={() => setTab("settings")}>Settings</button> <button onClick={() => setTab("home")}>Rooms and templates</button>
        </nav>
      )}
      {(manager || tab === "me" || tab === "mine" || tab === "myday" || ((floor || user.role === "cook") && ["attendance", "care", "incidents", "announce", "meals", "safety"].includes(tab))) && tab !== "home" ? (
        <main>
          {tab === "leads" && <Leads />}
          {tab === "tasks" && <Tasks />}
          {tab === "waitlist" && <Waitlist />}
          {tab === "rates" && <RateSheets />}
          {tab === "reports" && <ReportsHub />}
          {tab === "dashboard" && <HomeDashboard goto={setTab} showMoney={money} />}
          {tab === "finance" && money && <Finance />}
          {tab === "billing" && money && <Billing />}
          {tab === "attendance" && (manager || floor) && <Attendance user={user} />}
          {tab === "care" && (manager || floor) && <DailyCare user={user} />}
          {tab === "incidents" && (manager || floor) && <Incidents user={user} />}
          {tab === "announce" && (manager || floor) && <Announcements user={user} />}
          {tab === "oversight" && money && <MessageOversight />}
          {tab === "familydesk" && manager && <FamilyDesk canDecide={user.role === "admin" || user.role === "director"} />}
          {tab === "meals" && <Meals user={user} />}
          {tab === "safety" && (manager || floor) && <Safety user={user} />}
          {tab === "contracts" && manager && <Contracts user={user} />}
          {tab === "families" && manager && <Families />}
          {tab === "health" && manager && <HealthCare user={user} />}
          {tab === "operations" && <Operations />}
          {tab === "roomtasks" && <RoomTasks user={user} />}
          {tab === "myday" && <MyDay />}
          {tab === "settings" && <Settings user={user} />}
          {tab === "forecast" && <Forecast />}
          {tab === "staff" && <Staff user={user} />}
          {tab === "training" && <Training user={user} />}
          {tab === "requests" && <PendingRequests />}
          {tab === "children" && <Children />}
          {tab === "setup" && <><ShiftPatterns user={user} /><RoomCombining user={user} /></>}
          {tab === "timeclock" && <TimeClock user={user} />}
          {tab === "review" && <Review user={user} />}
          {tab === "calendar" && <CalendarLink />}
          {tab === "schedule" && <Schedule user={user} />}
          {tab === "mine" && <MySchedule user={user} />}
          {tab === "me" && <MyProfile />}
        </main>
      ) : (
      <main>
        <section>
          <h2>Rooms</h2>
          {rooms && (
            <table>
              <thead><tr><th>Room</th><th>Capacity</th><th>Ratio</th></tr></thead>
              <tbody>{rooms.rooms.map((r) => <tr key={r.id}><td>{r.name}</td><td>{r.capacity}</td><td>{r.ratio}</td></tr>)}</tbody>
            </table>
          )}
          {rooms && <p>Total {rooms.total_capacity} of {rooms.licensed_capacity} licensed</p>}
        </section>
        {manager && (
          <section>
            <h2>Message templates</h2>
            <p className="ok">{msg}</p>
            <table>
              <thead><tr><th>Template</th><th>Lang</th><th>Version</th><th>Status</th><th /></tr></thead>
              <tbody>
                {templates.map((t) => (
                  <tr key={t.id}>
                    <td>{t.key}</td><td>{t.language}</td><td>{t.version}</td>
                    <td>{t.approved ? "Approved" : "Needs approval"}</td>
                    <td>{user.role === "director" && !t.approved && <button onClick={() => approve(t)}>Approve</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </main>
      )}
    </>
  );
}

function ChangePassword({ onDone }: { onDone: () => void }) {
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    try { await api("/api/auth/password", "POST", { current_password: cur, new_password: next }); onDone(); }
    catch (err) { setError((err as Error).message); }
  }
  return (
    <main><section>
      <h2>Choose a new password</h2>
      <p>Replace your temporary password before you continue (at least 12 characters).</p>
      <form onSubmit={submit}>
        <input type="password" value={cur} onChange={(e) => setCur(e.target.value)} placeholder="Temporary password" /><br />
        <input type="password" value={next} onChange={(e) => setNext(e.target.value)} placeholder="New password" /><br />
        <button>Save password</button>
      </form>
      <p className="error">{error}</p>
    </section></main>
  );
}

function SetPassword({ token }: { token: string }) {
  const [pw, setPw] = useState("");
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    try { await api("/api/auth/set-password", "POST", { token, new_password: pw }); window.location.replace("/"); }
    catch (err) { setError((err as Error).message); }
  }
  return (
    <main><section>
      <h2>Welcome to Rayan Academy</h2>
      <p>Choose a password for your family account (at least 12 characters).</p>
      <form onSubmit={submit}>
        <input type="password" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="New password" aria-label="New password" /><br />
        <button>Save password and sign in</button>
      </form>
      <p className="error" role="alert">{error}</p>
    </section></main>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const invite = new URLSearchParams(window.location.search).get("invite");
  const [checked, setChecked] = useState(false);
  const refresh = () =>
    api<User>("/api/auth/me").then(setUser).catch(() => setUser(null)).finally(() => setChecked(true));
  useEffect(() => { refresh(); }, []);
  if (invite) return <SetPassword token={invite} />;
  if (!checked) return null;
  if (!user) return <Login onDone={refresh} />;
  if (user.must_change_password) return <ChangePassword onDone={refresh} />;
  if (user.role === "parent") return <Portal user={user} onLogout={async () => { await api("/api/auth/logout", "POST"); setUser(null); }} />;
  return <Dashboard user={user} onLogout={async () => { await api("/api/auth/logout", "POST"); setUser(null); }} />;
}
