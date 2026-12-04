import { useCallback, useEffect, useState } from "react";
import {
  ApiError, addKeyword, getSettings, getSources, listKeywords, onUnauthorized,
  type Item, type Keyword, type SettingsMap, type SourceInfo,
} from "./api";
import { Player } from "./components/Player";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { Archive } from "./pages/Archive";
import { Feed } from "./pages/Feed";
import { Login } from "./pages/Login";
import { Settings } from "./pages/Settings";

const SOURCES_REFRESH_MS = 30_000;

const readRoute = () => window.location.hash.replace(/^#\/?/, "") || "feed";

function useHashRoute() {
  const [route, setRoute] = useState(readRoute);
  useEffect(() => {
    const on = () => setRoute(readRoute());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export default function App() {
  // null = not yet known (first request pending)
  const [authed, setAuthed] = useState<boolean | null>(null);
  const route = useHashRoute();
  const markAuthed = useCallback(() => setAuthed(true), []);

  useEffect(() => {
    onUnauthorized(() => setAuthed(false));
    return () => onUnauthorized(null);
  }, []);

  if (authed === false) return <Login onSuccess={markAuthed} />;
  return <Shell route={route} authed={authed} onAuthed={markAuthed} />;
}

function Shell({ route, authed, onAuthed }: { route: string; authed: boolean | null; onAuthed: () => void }) {
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [keywords, setKeywords] = useState<Keyword[]>([]);
  const [settings, setSettings] = useState<SettingsMap | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [keywordId, setKeywordId] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [playing, setPlaying] = useState<Item | null>(null);

  const [loadError, setLoadError] = useState<string | null>(null);

  // Background refresh: failures are ignored (401 is handled globally).
  const refreshSources = useCallback(async () => {
    try {
      const r = await getSources();
      setSources(r.sources);
      onAuthed();
    } catch { /* keep showing the last known state */ }
  }, [onAuthed]);

  const initialLoad = useCallback(async () => {
    setLoadError(null);
    try {
      const r = await getSources();
      setSources(r.sources);
      onAuthed();
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) {
        setLoadError(e instanceof Error ? e.message : "Could not reach the server");
      }
      return;
    }
    listKeywords().then(setKeywords).catch(() => {});
  }, [onAuthed]);

  useEffect(() => { void initialLoad(); }, [initialLoad]);

  // Re-read settings when returning to the feed so `feed.hide_seen` changes apply.
  // On failure fall back to defaults (hide_seen off) so the feed still renders.
  const onArchiveRoute = route.startsWith("archive");
  const onFeedRoute = !route.startsWith("settings") && !onArchiveRoute;
  useEffect(() => {
    if (onFeedRoute) getSettings().then(setSettings).catch(() => setSettings({}));
  }, [onFeedRoute]);

  useEffect(() => {
    const t = setInterval(() => void refreshSources(), SOURCES_REFRESH_MS);
    return () => clearInterval(t);
  }, [refreshSources]);

  const addKw = useCallback(async (text: string) => {
    const kw = await addKeyword(text);
    setKeywords((k) => [...k, kw]);
  }, []);

  const closePlayer = useCallback(() => setPlaying(null), []);

  if (authed === null) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-bg p-4">
        {loadError && (
          <div role="alert" className="max-w-sm rounded-lg border border-bad/40 bg-panel p-5 text-center">
            <p className="mb-3 text-sm text-bad">Could not load: {loadError}</p>
            <button onClick={() => void initialLoad()}
              className="rounded-md bg-accent px-4 py-1.5 text-sm font-semibold text-bg hover:brightness-110">
              Retry
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex h-screen flex-col bg-bg text-ink">
      <TopBar q={q} onSearch={setQ} onMenu={() => setMenuOpen(true)} />
      <div className="flex min-h-0 flex-1">
        {onFeedRoute && (
          <Sidebar
            sources={sources} keywords={keywords}
            activeSource={source} activeKeyword={keywordId}
            onSelectSource={setSource} onSelectKeyword={setKeywordId}
            onAddKeyword={addKw}
            open={menuOpen} onClose={() => setMenuOpen(false)}
          />
        )}
        <main className="min-w-0 flex-1 overflow-y-auto">
          {onArchiveRoute ? (
            <Archive q={q} onPlay={setPlaying} />
          ) : !onFeedRoute ? (
            <Settings />
          ) : (
            settings !== null && (
              <Feed
                source={source} keywordId={keywordId} q={q}
                hideSeen={settings["feed.hide_seen"] === true}
                onPlay={setPlaying} onCountsChanged={refreshSources}
              />
            )
          )}
        </main>
      </div>
      {playing && <Player item={playing} onClose={closePlayer} />}
    </div>
  );
}
