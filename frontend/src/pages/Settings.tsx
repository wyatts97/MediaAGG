import { useEffect, useState } from "react";
import {
  getSettings, getSources, listKeywords,
  type Keyword, type SettingsMap, type SourcesResponse,
} from "../api";
import { ArchiveSection } from "./settings/Archive";
import { FeedSection } from "./settings/Feed";
import { KeywordsSection } from "./settings/Keywords";
import { SecuritySection } from "./settings/Security";
import { SourcesSection } from "./settings/Sources";

export function Settings() {
  const [settings, setSettings] = useState<SettingsMap | null>(null);
  const [sources, setSources] = useState<SourcesResponse | null>(null);
  const [keywords, setKeywords] = useState<Keyword[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getSettings(), getSources(), listKeywords()])
      .then(([s, src, kw]) => { setSettings(s); setSources(src); setKeywords(kw); })
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load settings"));
  }, []);

  return (
    <div className="mx-auto max-w-3xl p-6">
      <a href="#/" className="text-sm text-accent hover:underline">← Back to feed</a>
      <h1 className="mb-4 mt-3 text-xl font-bold">Settings</h1>
      {error && <p role="alert" className="text-sm text-bad">Could not load settings: {error}</p>}
      {settings && sources && keywords && (
        <>
          <KeywordsSection initial={keywords} />
          <SourcesSection settings={settings} sources={sources} onSaved={setSettings} />
          <ArchiveSection settings={settings} onSaved={setSettings} />
          <FeedSection settings={settings} onSaved={setSettings} />
          <SecuritySection />
        </>
      )}
    </div>
  );
}
