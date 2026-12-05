import { useState } from "react";
import type { SettingsMap } from "../../api";
import { Section, inputCls } from "./common";
import { patchSettings } from "../../api";
import { toast } from "../../components/Toast";

const SOURCES = ["youtube", "reddit", "bluesky", "tiktok", "x"];
const HEIGHTS = [480, 720, 1080, 1440, 2160];

export function ArchiveSection({ settings, onSaved }: { settings: SettingsMap; onSaved: (s: SettingsMap) => void }) {
  const [cap, setCap] = useState(String(settings["archive.cap_gb"] ?? ""));
  const perSource = (settings["archive.sources"] ?? {}) as Record<string, boolean>;
  const whenFull = settings["archive.when_full"];

  async function save(patch: SettingsMap) {
    try {
      await patchSettings(patch);
      onSaved({ ...settings, ...patch });
      toast("ok", "Archive settings saved");
    } catch (e) {
      toast("err", e instanceof Error ? e.message : "Failed to save");
    }
  }

  return (
    <Section title="Archive">
      <label className="mb-3 flex items-center gap-2 text-sm">
        <input type="checkbox" role="switch" aria-label="Auto-download" checked={settings["archive.enabled"] === true}
          onChange={(e) => void save({ "archive.enabled": e.target.checked })} />
        Auto-download matched videos
      </label>
      <div className="mb-3 flex flex-wrap gap-4 text-sm">
        {SOURCES.map((s) => (
          <label key={s} className="flex items-center gap-1">
            <input type="checkbox" aria-label={`Archive ${s}`} checked={perSource[s] === true}
              onChange={(e) => void save({ "archive.sources": { ...perSource, [s]: e.target.checked } })} />
            {s}
          </label>
        ))}
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-4 text-sm">
        <label className="flex items-center gap-2">
          Max quality
          <select aria-label="Max quality" value={String(settings["archive.max_height"])} className={inputCls}
            onChange={(e) => void save({ "archive.max_height": Number(e.target.value) })}>
            {HEIGHTS.map((h) => <option key={h} value={h}>{h}p</option>)}
          </select>
        </label>
        <label className="flex items-center gap-2">
          Storage cap
          <input type="number" min={1} aria-label="Storage cap (GB)" value={cap} className={`${inputCls} w-24`}
            onChange={(e) => setCap(e.target.value)}
            onBlur={() => { if (cap !== "" && Number(cap) !== settings["archive.cap_gb"]) void save({ "archive.cap_gb": Number(cap) }); }} />
          GB
        </label>
      </div>
      <fieldset className="mb-3 text-sm">
        <legend className="mb-1 text-xs text-muted">When the cap is reached</legend>
        {[["stop", "Stop downloading"], ["delete_oldest", "Delete oldest archived"]].map(([v, text]) => (
          <label key={v} className="mr-4 inline-flex items-center gap-1">
            <input type="radio" name="when_full" checked={whenFull === v}
              onChange={() => void save({ "archive.when_full": v })} />
            {text}
          </label>
        ))}
      </fieldset>
      <div className="mb-2 text-sm">
        <label className="mr-2 text-muted" htmlFor="archive-folder">Folder</label>
        <input id="archive-folder" readOnly value="/archive" className={`${inputCls} w-40 text-muted`} />
      </div>
    </Section>
  );
}
