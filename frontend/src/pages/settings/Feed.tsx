import { useState } from "react";
import type { SettingsMap } from "../../api";
import { Section, inputCls } from "./common";
import { toast } from "../../components/Toast";
import { patchSettings } from "../../api";

export function FeedSection({ settings, onSaved }: { settings: SettingsMap; onSaved: (s: SettingsMap) => void }) {
  const [days, setDays] = useState(String(settings["feed.retention_days"] ?? ""));
  const [hideSeen, setHideSeen] = useState(settings["feed.hide_seen"] === true);

  async function saveRetention() {
    if (days === "") return;
    const value = Number(days);
    if (value === settings["feed.retention_days"]) return;
    try {
      await patchSettings({ "feed.retention_days": value });
      onSaved({ ...settings, "feed.retention_days": value });
      toast("ok", "Retention days updated");
    } catch (e) {
      toast("err", e instanceof Error ? e.message : "Failed to save");
      setDays(String(settings["feed.retention_days"] ?? ""));
    }
  }

  async function toggleHideSeen(checked: boolean) {
    if (checked === settings["feed.hide_seen"]) return;
    try {
      await patchSettings({ "feed.hide_seen": checked });
      onSaved({ ...settings, "feed.hide_seen": checked });
      toast("ok", checked ? "Hidden seen items" : "Showing all items");
    } catch (e) {
      toast("err", e instanceof Error ? e.message : "Failed to save");
      setHideSeen(!checked);
    }
  }

  return (
    <Section title="Feed">
      <label className="mb-3 flex items-center gap-2 text-sm">
        Keep unarchived items for
        <input type="number" min={1} aria-label="Retention days" value={days} className={`${inputCls} w-20`}
          onChange={(e) => setDays(e.target.value)}
          onBlur={saveRetention} />
        days
      </label>
      <label className="mb-2 flex items-center gap-2 text-sm">
        <input type="checkbox" aria-label="Hide seen" checked={hideSeen}
          onChange={(e) => toggleHideSeen(e.target.checked)} />
        Hide seen items
      </label>
    </Section>
  );
}
