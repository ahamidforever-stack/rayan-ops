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
    const d = detail.detail;
    throw new Error(typeof d === "string" ? d : d && typeof d.message === "string" ? d.message : res.statusText);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

/** Send a file (multipart). The browser sets the content type, so none is given here. */
export async function upload<T>(path: string, file: File, fields: Record<string, string> = {}): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  const res = await fetch(path, { method: "POST", headers: { "X-CSRF-Token": csrf() }, body: form, credentials: "same-origin" });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof detail.detail === "string" ? detail.detail : res.statusText);
  }
  return res.json();
}

/** Send a form with several fields and files (multipart). */
export async function uploadForm<T>(path: string, fields: Record<string, string>, files: File[]): Promise<T> {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  for (const f of files) form.append("files", f);
  const res = await fetch(path, { method: "POST", headers: { "X-CSRF-Token": csrf() }, body: form, credentials: "same-origin" });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof detail.detail === "string" ? detail.detail : res.statusText);
  }
  return res.json();
}

export type User = { id: number; name: string; role: string; email: string; must_change_password?: boolean };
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

export type TItem = {
  type_id: number; type_name: string; kind: string; status: string; completed_on: string | null;
  expires_on: string | null; days_left: number | null; record_id: number | null; detail: string;
};
export type Req = {
  id: number; user_id: number; kind: string; status: string; summary: string; note: string | null;
  decision_note: string | null; created_at: string; name?: string;
};
export type Window = { weekday: number; start: string; end: string };
export type Profile = {
  user_id: number; name: string; email?: string; role: string; job_title?: string; training: TItem[];
  availability: Window[]; requests: Req[];
  exceptions: { id: number; kind: string; start_date: string; end_date: string; start: string | null; end: string | null }[];
};
export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const JOB_TITLES = ["director", "office_assistant", "lead_teacher", "assistant_teacher", "floater", "substitute", "cook"];
