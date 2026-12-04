import { useEffect, useState } from "react";
import {
  addXAccount, listXAccounts, removeXAccount,
  type SettingsMap, type SourceInfo, type SourcesResponse, type XAccount,
} from "../../api";
import { StatusDot } from "../../components/StatusDot";
import {
  BurnerWarning, FlashMsg, MASK, Section, btnCls, errText, inputCls, useSave, type Flash,
} from "./common";

interface CredField { key: string; label: string; secret: boolean }
const LABELS: Record<string, string> = {
  youtube: "YouTube", reddit: "Reddit", bluesky: "Bluesky", tiktok: "TikTok", x: "X",
};
const CREDS: Record<string, CredField[]> = {
  youtube: [{ key: "youtube.api_key", label: "YouTube API key", secret: true }],
  reddit: [
    { key: "reddit.client_id", label: "Reddit client ID", secret: false },
    { key: "reddit.client_secret", label: "Reddit client secret", secret: true },
  ],
  bluesky: [
    { key: "bluesky.handle", label: "Bluesky handle", secret: false },
    { key: "bluesky.app_password", label: "Bluesky app password", secret: true },
  ],
  tiktok: [{ key: "tiktok.ms_token", label: "TikTok ms_token (optional)", secret: true }],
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
  const { save, flash, busy } = useSave(onSaved);

  async function submit() {
    const patch: SettingsMap = {
      [`source_enabled.${name}`]: enabled,
      [`poll_interval_min.${name}`]: Number(interval),
    };
    for (const f of fields) {
      const v = drafts[f.key];
      if (f.secret ? v !== "" : v !== String(settings[f.key] ?? "")) patch[f.key] = v;
    }
    if (await save(patch)) {
      setDrafts((d) => Object.fromEntries(fields.map((f) => [f.key, f.secret ? "" : d[f.key]])));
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
          <input id={f.key} aria-label={f.label}
            type={f.secret ? "password" : "text"} autoComplete="off"
            placeholder={f.secret && settings[f.key] === MASK ? MASK : ""}
            value={drafts[f.key]} onChange={(e) => setDrafts((d) => ({ ...d, [f.key]: e.target.value }))}
            className={`${inputCls} w-full max-w-md`} />
        </div>
      ))}
      <dl className="mb-2 text-xs text-muted">
        <div>Last success: {info?.last_success_at ? new Date(info.last_success_at).toLocaleString() : "never"}</div>
        {info?.last_error && <div className="text-bad">Last error: {info.last_error}</div>}
      </dl>
      <div className="flex items-center gap-3">
        <button className={btnCls} disabled={busy} onClick={() => void submit()}>Save {label}</button>
        <FlashMsg flash={flash} />
      </div>
    </div>
  );
}

function XAccounts() {
  const [accounts, setAccounts] = useState<XAccount[]>([]);
  const [username, setUsername] = useState("");
  const [cookies, setCookies] = useState("");
  const [flash, setFlash] = useState<Flash>(null);

  useEffect(() => { listXAccounts().then(setAccounts).catch(() => {}); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await addXAccount(username, cookies);
      setUsername(""); setCookies("");
      setFlash({ kind: "ok", text: "Account added" });
      setAccounts(await listXAccounts());
    } catch (err) {
      setFlash({ kind: "err", text: errText(err) });
    }
  }
  async function remove(u: string) {
    try {
      await removeXAccount(u);
      setAccounts((a) => a.filter((x) => x.username !== u));
    } catch (err) {
      setFlash({ kind: "err", text: errText(err) });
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
        <input aria-label="X username" placeholder="Username" value={username}
          onChange={(e) => setUsername(e.target.value)} className={`${inputCls} block w-full max-w-md`} />
        <textarea aria-label="X cookies" placeholder="Cookies (e.g. auth_token=...; ct0=...)" value={cookies}
          onChange={(e) => setCookies(e.target.value)} rows={3} className={`${inputCls} block w-full max-w-md`} />
        <div className="flex items-center gap-3">
          <button type="submit" className={btnCls} disabled={!username.trim() || !cookies.trim()}>Add X account</button>
          <FlashMsg flash={flash} />
        </div>
      </form>
    </div>
  );
}
