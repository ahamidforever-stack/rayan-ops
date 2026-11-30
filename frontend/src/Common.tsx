import { TItem } from "./api";

export const label = (s: string) => s.replace(/_/g, " ");

export function Badge({ status, text }: { status: string; text?: string }) {
  // colour plus a word, so it does not rely on colour alone
  return <span className={`badge ${status}`}>{text ?? status}</span>;
}

export function itemText(i: TItem): string {
  if (i.detail) return i.detail;
  if (i.status === "missing") return "not on file";
  if (i.expires_on) return i.days_left !== null && i.days_left < 0 ? `expired ${i.expires_on}` : `expires ${i.expires_on}`;
  return i.completed_on ? `done ${i.completed_on}` : "";
}

export function TrainingList({ items }: { items: TItem[] }) {
  if (!items.length) return <p>Nothing is required for this role yet.</p>;
  return (
    <table>
      <thead><tr><th>Item</th><th>Status</th><th>Detail</th></tr></thead>
      <tbody>
        {items.map((i) => (
          <tr key={i.type_id}><td>{i.type_name}</td><td><Badge status={i.status} /></td><td>{itemText(i)}</td></tr>
        ))}
      </tbody>
    </table>
  );
}
