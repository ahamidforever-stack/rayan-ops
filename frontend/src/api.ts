function csrf(): string {
  return document.cookie.split("; ").find((c) => c.startsWith("csrf_token="))?.split("=")[1] ?? "";
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof detail.detail === "string" ? detail.detail : res.statusText);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export type User = { id: number; name: string; role: string; email: string };
export type Room = { id: number; name: string; capacity: number; ratio: string; mixed_ratio_children: number | null };
export type Template = {
  id: number; key: string; language: string; version: number; subject: string; body: string; approved: boolean;
};

export type LeadRow = {
  id: number; parent_name: string; email: string | null; phone: string | null; child_name: string | null;
  program: string | null; source: string; language: string; status: string; cca: boolean;
  cca_approved: boolean; paid: boolean; replied: boolean; next_action_date: string | null;
  paperwork_done: number; paperwork_total: number;
};
export type LeadDetail = LeadRow & {
  paperwork: { item: string; done: boolean }[];
  tours: { id: number; scheduled_at: string; outcome: string }[];
  notes: { id: number; kind: string; body: string; created_at: string }[];
};
