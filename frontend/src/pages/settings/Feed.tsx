import { useState } from "react";
import type { SettingsMap } from "../../api";
import { FlashMsg, Section, inputCls, useSave } from "./common";

export function FeedSection({ settings, onSaved }: { settings: SettingsMap; onSaved: (s: SettingsMap) => void }) {
  const { save, flash } = useSave(onSaved);
  const [days, setDays] = useState(String(settings["feed.retention_days"] ?? ""));
  return (
    <Section title="Feed">
      <label className="mb-3 flex items-center gap-2 text-sm">
        Keep unarchived items for
        <input type="number" min={1} aria-label="Retention days" value={days} className={`${inputCls} w-20`}
          onChange={(e) => setDays(e.target.value)}
          onBlur={() => { if (days !== "" && Number(days) !== settings["feed.retention_days"]) void save({ "feed.retention_days": Number(days) }); }} />
        days
      </label>
      <label className="mb-2 flex items-center gap-2 text-sm">
        <input type="checkbox" aria-label="Hide seen" checked={settings["feed.hide_seen"] === true}
          onChange={(e) => void save({ "feed.hide_seen": e.target.checked })} />
        Hide seen items
      </label>
      <FlashMsg flash={flash} />
    </Section>
  );
}
