import { useCallback, useEffect, useState } from "react";
import {
  getSettings, getSources, listKeywords,
  type Keyword, type SettingsMap, type SourcesResponse,
} from "../api";
import { ArchiveSection } from "./settings/Archive";
import { FeedSection } from "./settings/Feed";
import { KeywordsSection } from "./settings/Keywords";
import { SecuritySection } from "./settings/Security";
import { SourcesSection } from "./settings/Sources";
import { SettingsSkeleton } from "../components/Skeleton";
import { toast } from "../components/Toast";

export function Settings() {
  const [settings, setSettings] = useState<SettingsMap | null>(null);
  const [sources, setSources] = useState<SourcesResponse | null>(null);
  const [keywords, setKeywords] = useState<Keyword[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([getSettings(), getSources(), listKeywords()])
      .then(([s, src, kw]) => { setSettings(s); setSources(src); setKeywords(kw); setLoaded(true); })
      .catch((e) => { setError(e instanceof Error ? e.message : "Could not load settings"); setLoaded(true); });
  }, []);

  const wrappedSetSettings = useCallback((patch: SettingsMap) => {
    setSettings((prev) => prev ? { ...prev, ...patch } : patch);
    toast("ok", "Settings saved");
  }, []);

  if (!loaded) return <SettingsSkeleton />;

  return (
    <div className="mx-auto max-w-3xl p-6">
      <a href="#/" className="text-sm text-accent hover:underline">← Back to feed</a>
      <h1 className="mb-4 mt-3 text-xl font-bold">Settings</h1>
      {error && <p role="alert" className="text-sm text-bad">Could not load settings: {error}</p>}
      {settings && sources && keywords && (
        <>
          <KeywordsSection initial={keywords} onSaved={wrappedSetSettings} />
          <SourcesSection settings={settings} sources={sources} onSaved={wrappedSetSettings} />
          <ArchiveSection settings={settings} onSaved={wrappedSetSettings} />
          <FeedSection settings={settings} onSaved={wrappedSetSettings} />
          <SecuritySection />
        </>
      )}
    </div>
  );
}
