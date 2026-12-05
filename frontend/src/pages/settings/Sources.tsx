import { useEffect, useRef, useState } from "react";
import {
  addXAccount, getSourceTest, listXAccounts, removeXAccount, patchSettings, startSourceTest,
  type SettingsMap, type SourceInfo, type SourcesResponse, type SourceTestResult, type XAccount,
} from "../../api";
import { StatusDot } from "../../components/StatusDot";
import { BurnerWarning, MASK, Section, btnCls, errText, inputCls } from "./common";
import { toast } from "../../components/Toast";

interface CredField { key: string; label: string; secret: boolean; multiline?: boolean }
const LABELS: Record<string, string> = {
  youtube: "YouTube", reddit: "Reddit", bluesky: "Bluesky", tiktok: "TikTok", x: "X",
};
const CREDS: Record<string, CredField[]> = {
  youtube: [{ key: "youtube.api_key", label: "YouTube API key", secret: true }],
  reddit: [
    { key: "reddit.client_id", label: "Reddit client ID (optional: blank uses the public endpoint; see README for getting one)", secret: false },
    { key: "reddit.client_secret", label: "Reddit client secret (optional)", secret: true },
  ],
  bluesky: [
    { key: "bluesky.handle", label: "Bluesky handle", secret: false },
    { key: "bluesky.app_password", label: "Bluesky app password", secret: true },
  ],
  tiktok: [
    { key: "tiktok.cookies", label: "TikTok cookies from a logged-in browser: paste a whole cookies.txt, a Cookie header, or a JSON export (needs sessionid)", secret: true, multiline: true },
    { key: "tiktok.ms_token", label: "TikTok ms_token (optional if cookies include msToken)", secret: true },
  ],
  x: [],
};

interface Props {
  settings: SettingsMap;
  sources: SourcesResponse;
  onSaved: (s: SettingsMap) => void;
}

export function SourcesSection({ settings, sources, onSaved }: Props) {
  const byName = new Map(sources.sources.map((s) => [s.name, s]));
  const { projected, limit } = sources.youtube_quota;
  return (
    <Section title="Sources">
      <div className="space-y-4">
        {Object.keys(LABELS).map((name) => (
          <SourceCard key={name} name={name} info={byName.get(name)} settings={settings} onSaved={onSaved}>
            {name === "youtube" && (
              <p className={`text-sm ${projected > limit ? "text-bad" : "text-muted"}`}>
                {`${projected.toLocaleString("en-US")} / ${limit.toLocaleString("en-US")} units per day`}
              </p>
            )}
            {name === "x" && <XAccounts />}
          </SourceCard>
        ))}
      </div>
    </Section>
  );
}

function SourceCard({ name, info, settings, onSaved, children }: {
  name: string; info?: SourceInfo; settings: SettingsMap; onSaved: (s: SettingsMap) => void;
  children?: React.ReactNode;
}) {
  const label = LABELS[name];
  const fields = CREDS[name];
  const [enabled, setEnabled] = useState(settings[`source_enabled.${name}`] === true);
  const [interval, setIntervalMin] = useState(String(settings[`poll_interval_min.${name}`] ?? ""));
  // Secrets start empty (masked placeholder); plain fields start from the stored value.
  const [drafts, setDrafts] = useState<Record<string, string>>(
    () => Object.fromEntries(fields.map((f) => [f.key, f.secret ? "" : String(settings[f.key] ?? "")])),
  );
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    const patch: SettingsMap = {
      [`source_enabled.${name}`]: enabled,
      [`poll_interval_min.${name}`]: Number(interval),
    };
    for (const f of fields) {
      const v = drafts[f.key];
      if (f.secret ? v !== "" : v !== String(settings[f.key] ?? "")) patch[f.key] = v;
    }
    try {
      await patchSettings(patch);
      onSaved({ ...settings, ...patch });
      setDrafts((d) => Object.fromEntries(fields.map((f) => [f.key, f.secret ? "" : d[f.key]])));
      toast("ok", `${label} settings saved`);
    } catch (e) {
      toast("err", e instanceof Error ? e.message : "Failed to save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-md border border-line p-3">
      <div className="mb-2 flex items-center gap-2">
        <StatusDot name={name} status={info?.status ?? "off"} />
        <h3 className="font-semibold">{label}</h3>
        <label className="ml-auto flex items-center gap-2 text-sm">
          <input type="checkbox" role="switch" aria-label={`${label} enabled`} checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)} />
          Enabled
        </label>
      </div>
      <div className="mb-2 flex items-center gap-2 text-sm">
        <label htmlFor={`int-${name}`}>Poll every</label>
        <input id={`int-${name}`} type="number" min={1} value={interval}
          onChange={(e) => setIntervalMin(e.target.value)} className={`${inputCls} w-20`} />
        <span>min</span>
      </div>
      {children}
      {(name === "x" || name === "tiktok") && <BurnerWarning />}
      {fields.map((f) => (
        <div key={f.key} className="mb-2">
          <label htmlFor={f.key} className="mb-1 block text-xs text-muted">{f.label}</label>
          {f.multiline ? (
            // Multi-line so a pasted cookies.txt keeps its line breaks; cleared after saving.
            <textarea id={f.key} aria-label={f.label} rows={4} autoComplete="off" spellCheck={false}
              placeholder={settings[f.key] === MASK ? `${MASK} saved; paste again to replace` : ""}
              value={drafts[f.key]} onChange={(e) => setDrafts((d) => ({ ...d, [f.key]: e.target.value }))}
              className={`${inputCls} w-full max-w-md font-mono text-xs`} />
          ) : (
            <input id={f.key} aria-label={f.label}
              type={f.secret ? "password" : "text"} autoComplete="off"
              placeholder={f.secret && settings[f.key] === MASK ? MASK : ""}
              value={drafts[f.key]} onChange={(e) => setDrafts((d) => ({ ...d, [f.key]: e.target.value }))}
              className={`${inputCls} w-full max-w-md`} />
          )}
        </div>
      ))}
      <dl className="mb-2 text-xs text-muted">
        <div>Last success: {info?.last_success_at ? new Date(info.last_success_at).toLocaleString() : "never"}</div>
        {info?.last_error && <div className="text-bad">Last error: {info.last_error}</div>}
      </dl>
      <div className="flex items-center gap-3">
        <button className={btnCls} disabled={busy} onClick={() => void submit()}>Save {label}</button>
      </div>
      <SourceTester name={name} label={label} />
    </div>
  );
}

const TEST_POLL_MS = 2000;
const TEST_MAX_POLLS = 80; // ~160 s; the worker gives up after 120 s

/** Runs one live search in the worker (nothing is added to the feed) and shows what came back. */
function SourceTester({ name, label }: { name: string; label: string }) {
  const [query, setQuery] = useState("");
  const [test, setTest] = useState<SourceTestResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  async function run() {
    setRunning(true); setError(null); setTest(null);
    try {
      let t = await startSourceTest(name, query.trim() || undefined);
      if (!alive.current) return;
      setTest(t);
      for (let i = 0; t.status !== "done" && i < TEST_MAX_POLLS; i++) {
        await new Promise((r) => setTimeout(r, TEST_POLL_MS));
        if (!alive.current) return;
        t = await getSourceTest(t.id);
        if (!alive.current) return;
        setTest(t);
      }
      if (t.status !== "done") setError("No answer from the worker. Is the worker container running?");
    } catch (err) {
      if (alive.current) setError(errText(err));
    } finally {
      if (alive.current) setRunning(false);
    }
  }

  const r = test?.result;
  return (
    <div className="mt-3 border-t border-line pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <input aria-label={`${label} test query`} placeholder="Test query (default: your first keyword)"
          value={query} onChange={(e) => setQuery(e.target.value)} className={`${inputCls} w-full max-w-xs`} />
        <button className={btnCls} disabled={running} onClick={() => void run()}>
          {running ? "Testing…" : `Test ${label}`}
        </button>
      </div>
      <p className="mt-1 text-xs text-muted">Save credentials first. The test searches the last 7 days and adds nothing to the feed itself; a passing test makes the worker poll this source right away, and that poll fills the feed and clears the old error.</p>
      {running && test && test.status !== "done" && (
        <p className="mt-2 text-sm text-muted">
          {test.status === "pending" ? "Waiting for the worker…" : "Searching…"} ({test.query})
        </p>
      )}
      {error && <p className="mt-2 text-sm text-bad">✗ {error}</p>}
      {test?.status === "done" && test.ok === false && (
        <p className="mt-2 break-words text-sm text-bad">✗ {r?.error ?? "Failed"} <span className="text-muted">({test.query})</span></p>
      )}
      {test?.status === "done" && test.ok && (
        <div className="mt-2 text-sm">
          <p className={r?.count ? "text-ok" : "text-warn"}>
            ✓ Working: {r?.count ?? 0} result{r?.count === 1 ? "" : "s"} for “{test.query}”
            {r?.count === 0 && " (the search ran, but nothing matched in the last 7 days)"}
          </p>
          {r?.fallback && <p className="text-xs text-warn">Used the fallback method.</p>}
          {r?.samples && r.samples.length > 0 && (
            <ul className="mt-1 list-disc pl-5 text-xs">
              {r.samples.map((s, i) => (
                <li key={i} className="truncate">
                  {s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="hover:underline">{s.title || s.url}</a>
                    : (s.title || "(untitled)")}
                  <span className="text-muted"> · {s.media_type}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

/** Accept a bare cookie value, forgiving a pasted `name=`, quotes, spaces or a trailing `;`. */
function cookieValue(raw: string, name: string): string {
  let v = raw.trim().replace(/;+$/, "").trim();
  if (v.toLowerCase().startsWith(`${name.toLowerCase()}=`)) v = v.slice(name.length + 1).trim();
  return v.replace(/^["']|["']$/g, "");
}

function XAccounts() {
  const [accounts, setAccounts] = useState<XAccount[]>([]);
  const [username, setUsername] = useState("");
  const [authToken, setAuthToken] = useState("");
  const [ct0, setCt0] = useState("");

  useEffect(() => { listXAccounts().then(setAccounts).catch(() => {}); }, []);

  const user = username.trim().replace(/^@/, "");
  const auth = cookieValue(authToken, "auth_token");
  const csrf = cookieValue(ct0, "ct0");

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await addXAccount(user, `auth_token=${auth}; ct0=${csrf}`);
      setUsername(""); setAuthToken(""); setCt0("");
      setAccounts(await listXAccounts());
      toast("ok", "Account added");
    } catch (err) {
      toast("err", err instanceof Error ? err.message : "Failed to add account");
    }
  }
  async function remove(u: string) {
    try {
      await removeXAccount(u);
      setAccounts((a) => a.filter((x) => x.username !== u));
      toast("ok", "Account removed");
    } catch (err) {
      toast("err", err instanceof Error ? err.message : "Failed to remove account");
    }
  }

  return (
    <div className="mb-3">
      <ul className="mb-2 text-sm">
        {accounts.map((a) => (
          <li key={a.username} className="flex items-center gap-2">
            <span>@{a.username}</span>
            {!a.active && <span className="text-xs text-warn">inactive</span>}
            <button aria-label={`Remove ${a.username}`} onClick={() => void remove(a.username)}
              className="text-muted hover:text-bad">×</button>
          </li>
        ))}
        {accounts.length === 0 && <li className="text-muted">No X accounts added.</li>}
      </ul>
      <form onSubmit={add} className="space-y-2">
        <p className="text-xs text-muted">
          From x.com logged in as the account: DevTools → Application → Cookies → https://x.com. Copy just the values.
        </p>
        <div>
          <label htmlFor="x-username" className="mb-1 block text-xs text-muted">Username</label>
          <input id="x-username" placeholder="burner_account" value={username} autoComplete="off"
            onChange={(e) => setUsername(e.target.value)} className={`${inputCls} block w-full max-w-md`} />
        </div>
        <div>
          <label htmlFor="x-auth-token" className="mb-1 block text-xs text-muted">auth_token value</label>
          <input id="x-auth-token" type="password" autoComplete="off" spellCheck={false} value={authToken}
            placeholder="40-character hex value"
            onChange={(e) => setAuthToken(e.target.value)} className={`${inputCls} block w-full max-w-md font-mono`} />
        </div>
        <div>
          <label htmlFor="x-ct0" className="mb-1 block text-xs text-muted">ct0 value</label>
          <input id="x-ct0" type="password" autoComplete="off" spellCheck={false} value={ct0}
            placeholder="long hex value"
            onChange={(e) => setCt0(e.target.value)} className={`${inputCls} block w-full max-w-md font-mono`} />
        </div>
        <button type="submit" className={btnCls} disabled={!user || !auth || !csrf}>Add X account</button>
      </form>
    </div>
  );
}
