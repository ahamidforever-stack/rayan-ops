import { useEffect, useState } from "react";
import { api } from "./api";

type Cat = { key: string; title: string; description: string };
type Report = { title: string; description: string; summary: [string, string | number][]; tables: { title: string; columns: string[]; rows: (string | number | null)[][] }[]; start: string; end: string };
const iso = (d: Date) => d.toISOString().slice(0, 10);

export default function ReportsHub() {
  const [cat, setCat] = useState<Cat[]>([]);
  const [key, setKey] = useState("leads");
  const today = new Date();
  const [start, setStart] = useState(iso(new Date(today.getTime() - 30 * 86400000)));
  const [end, setEnd] = useState(iso(today));
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Cat[]>("/api/reports/catalog").then(setCat); }, []);
  const run = () => {
    setError("");
    api<Report>(`/api/reports/run/${key}?start=${start}&end=${end}`).then(setR).catch((e) => { setR(null); setError((e as Error).message); });
  };
  useEffect(run, [key]);
  const current = cat.find((c) => c.key === key);
  return (
    <section>
      <h2>Reports</h2>
      <p className="reportnav">{cat.map((c) => <button key={c.key} className={c.key === key ? "on" : ""} onClick={() => setKey(c.key)}>{c.title}</button>)}</p>
      {current && <p>{current.description}</p>}
      <p>
        <label>From <input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>{" "}
        <label>To <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>{" "}
        <button onClick={run}>Show report</button>{" "}
        <a href={`/api/reports/run/${key}?start=${start}&end=${end}&format=csv`}>Download spreadsheet (CSV)</a>{" "}
        <button onClick={() => window.print()}>Print</button>
      </p>
      <p className="error">{error}</p>
      {r && (
        <>
          <h3>{r.title}</h3>
          <p>{r.description}</p>
          <table><tbody>{r.summary.map(([k, v]) => <tr key={k}><td>{k}</td><td><b>{v}</b></td></tr>)}</tbody></table>
          {r.tables.map((t) => (
            <div key={t.title}>
              <h4>{t.title}</h4>
              {t.rows.length === 0 ? <p>Nothing to show.</p> : (
                <table>
                  <thead><tr>{t.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>{t.rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j}>{v ?? ""}</td>)}</tr>)}</tbody>
                </table>
              )}
            </div>
          ))}
        </>
      )}
    </section>
  );
}
