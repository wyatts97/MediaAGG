export interface KeywordRef { id: number; text: string }
export interface Keyword { id: number; text: string; created_at: string }

export interface Item {
  id: number;
  source: string;
  source_id: string;
  url: string | null;
  title: string | null;
  author: string | null;
  published_at: string | null;
  found_at: string;
  media_type: "video" | "image" | "text" | string;
  thumbnail_url: string | null;
  embed_url: string | null;
  width: number | null;
  height: number | null;
  duration_s: number | null;
  seen: boolean;
  hidden: boolean;
  archive_status: string;
  archive_error: string | null;
  archived_at: string | null;
  keywords: KeywordRef[];
  media_url: string | null;
}

export interface ItemsPage { items: Item[]; next_cursor: string | null }

export type SourceStatus = "green" | "yellow" | "red" | "setup" | "off";
export interface SourceInfo {
  name: string;
  enabled: boolean;
  status: SourceStatus;
  last_success_at: string | null;
  last_error: string | null;
  unread_count: number;
  interval_min: number;
}
export interface SourcesResponse {
  sources: SourceInfo[];
  youtube_quota: { projected: number; limit: number };
}

export interface XAccount { username: string; active: boolean; last_used: string | null }
export type SettingsMap = Record<string, unknown>;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let unauthorizedHandler: (() => void) | null = null;
/** Registered by App: called whenever an API call returns 401. */
export function onUnauthorized(fn: (() => void) | null) {
  unauthorizedHandler = fn;
}

interface RequestOpts {
  /** When false, a 401 is thrown to the caller instead of showing the Login page. */
  authRedirect?: boolean;
}

async function request<T>(method: string, path: string, body?: unknown, opts: RequestOpts = {}): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      if (typeof j?.detail === "string") detail = j.detail;
    } catch { /* not json */ }
    if (res.status === 401 && path !== "/api/login" && opts.authRedirect !== false) unauthorizedHandler?.();
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const login = (password: string) => request<void>("POST", "/api/login", { password });
export const logout = () => request<void>("POST", "/api/logout");
export const changePassword = (current: string, next: string) =>
  request<void>("PUT", "/api/password", { current, new: next }, { authRedirect: false });

export interface ListItemsParams {
  source?: string | null;
  keyword_id?: number | null;
  q?: string;
  unseen?: boolean;
  archived?: boolean;
  cursor?: string | null;
  limit?: number;
  sort?: "newest" | "oldest" | "duration" | "relevance";
}
export function listItems(p: ListItemsParams = {}) {
  const qs = new URLSearchParams();
  if (p.source) qs.set("source", p.source);
  if (p.keyword_id != null) qs.set("keyword_id", String(p.keyword_id));
  if (p.q && p.q.trim()) qs.set("q", p.q.trim());
  if (p.unseen) qs.set("unseen", "1");
  if (p.archived) qs.set("archived", "1");
  if (p.cursor) qs.set("cursor", p.cursor);
  if (p.limit) qs.set("limit", String(p.limit));
  if (p.sort) qs.set("sort", p.sort);
  const s = qs.toString();
  return request<ItemsPage>("GET", `/api/items${s ? `?${s}` : ""}`);
}
export const markSeen = (id: number) => request<void>("POST", `/api/items/${id}/seen`);
export const hideItem = (id: number) => request<void>("POST", `/api/items/${id}/hide`);
export const archiveItem = (id: number) => request<void>("POST", `/api/items/${id}/archive`);
/** Delete the archived file; the item stays in the feed, unarchived. */
export const deleteArchive = (id: number) => request<void>("DELETE", `/api/items/${id}/archive`);
export interface ArchiveStatus { id: number; archive_status: string; archive_error: string | null; media_url: string | null }
export const getArchiveStatus = (ids: number[]) =>
  request<ArchiveStatus[]>("GET", `/api/items/archive-status?ids=${ids.join(",")}`);

export const listKeywords = () => request<Keyword[]>("GET", "/api/keywords");
export const addKeyword = (text: string) => request<Keyword>("POST", "/api/keywords", { text });
export const deleteKeyword = (id: number) => request<void>("DELETE", `/api/keywords/${id}`);

export interface Stats {
  total_items: number;
  archived_items: number;
  archived_bytes: number;
  by_source: Record<string, number>;
  by_day: Record<string, number>;
}
export const getStats = () => request<Stats>("GET", "/api/stats");
export const getSources = () => request<SourcesResponse>("GET", "/api/sources");
export const getSettings = () => request<SettingsMap>("GET", "/api/settings");
export const patchSettings = (patch: SettingsMap) => request<SettingsMap>("PATCH", "/api/settings", patch);

export interface SourceTestResult {
  id: number; source: string; query: string; status: "pending" | "running" | "done"; ok: boolean | null;
  result: {
    count?: number; fallback?: boolean; error?: string;
    samples?: { title: string; url: string | null; media_type: string }[];
  } | null;
}
export const startSourceTest = (name: string, query?: string) =>
  request<SourceTestResult>("POST", `/api/sources/${encodeURIComponent(name)}/test`, { query: query ?? null });
export const getSourceTest = (id: number) => request<SourceTestResult>("GET", `/api/sources/tests/${id}`);

export const listXAccounts =() => request<XAccount[]>("GET", "/api/x/accounts");
export const addXAccount = (username: string, cookies: string) =>
  request<{ username: string }>("POST", "/api/x/accounts", { username, cookies });
export const removeXAccount = (username: string) =>
  request<void>("DELETE", `/api/x/accounts/${encodeURIComponent(username)}`);
