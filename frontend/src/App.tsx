import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, addKeyword, getSettings, getSources, listKeywords, onUnauthorized,
  type Item, type Keyword, type SettingsMap, type SourceInfo,
} from "./api";
import { Player } from "./components/Player";
import { Rail } from "./components/Rail";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { ToastContainer } from "./components/Toast";
import { ShortcutsModal } from "./components/ShortcutsModal";
import { Archive } from "./pages/Archive";
import { Dashboard } from "./pages/Dashboard";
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
  const [playing, setPlaying] = useState<Item | null>(null);
  const [showShortcuts, setShowShortcuts] = useState(false);
  const focusedCardRef = useRef<HTMLElement | null>(null);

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
  const onDashboardRoute = route.startsWith("dashboard");
  const onFeedRoute = !route.startsWith("settings") && !onArchiveRoute && !onDashboardRoute;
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

  // Global keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't trigger shortcuts when typing in inputs
      const target = e.target as HTMLElement;
      if (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable) {
        if (e.key !== "Escape") return;
      }

      switch (e.key) {
        case "/":
          e.preventDefault();
          const searchInput = document.querySelector<HTMLInputElement>('input[type="search"]');
          searchInput?.focus();
          break;
        case "?":
          if (e.metaKey || e.ctrlKey) {
            e.preventDefault();
            setShowShortcuts(true);
          }
          break;
        case "Escape":
          if (playing) {
            closePlayer();
          } else if (showShortcuts) {
            setShowShortcuts(false);
          } else {
            const searchInput = document.querySelector<HTMLInputElement>('input[type="search"]');
            searchInput?.blur();
          }
          break;
        case "j":
        case "ArrowDown":
          if (!playing && !showShortcuts && onFeedRoute) {
            e.preventDefault();
            focusNextCard(1);
          }
          break;
        case "k":
        case "ArrowUp":
          if (!playing && !showShortcuts && onFeedRoute) {
            e.preventDefault();
            focusNextCard(-1);
          }
          break;
        case "Enter":
          if (focusedCardRef.current && !playing && !showShortcuts) {
            const playBtn = focusedCardRef.current.querySelector<HTMLButtonElement>('[aria-label^="Play"]');
            playBtn?.click();
          }
          break;
        case "s":
          if (focusedCardRef.current && !playing && !showShortcuts && !e.metaKey && !e.ctrlKey) {
            e.preventDefault();
            // Find the "Mark seen" equivalent - it's the onSeen handler
            const itemId = Number(focusedCardRef.current.dataset.itemId);
            if (itemId) {
              // Trigger the seen action via a custom event
              focusedCardRef.current.dispatchEvent(new CustomEvent("mark-seen", { detail: { id: itemId } }));
            }
          }
          break;
        case "h":
          if (focusedCardRef.current && !playing && !showShortcuts && !e.metaKey && !e.ctrlKey) {
            e.preventDefault();
            const itemId = Number(focusedCardRef.current.dataset.itemId);
            if (itemId) {
              focusedCardRef.current.dispatchEvent(new CustomEvent("hide-item", { detail: { id: itemId } }));
            }
          }
          break;
        case "a":
          if (focusedCardRef.current && !playing && !showShortcuts && !e.metaKey && !e.ctrlKey) {
            e.preventDefault();
            const itemId = Number(focusedCardRef.current.dataset.itemId);
            if (itemId) {
              focusedCardRef.current.dispatchEvent(new CustomEvent("archive-item", { detail: { id: itemId } }));
            }
          }
          break;
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [playing, showShortcuts, onFeedRoute, closePlayer]);

  function focusNextCard(direction: 1 | -1) {
    const cards = Array.from(document.querySelectorAll<HTMLElement>('main article[data-item-id]'));
    if (!cards.length) return;

    const currentIndex = focusedCardRef.current ? cards.indexOf(focusedCardRef.current) : -1;
    let nextIndex = currentIndex + direction;

    if (nextIndex < 0) nextIndex = cards.length - 1;
    if (nextIndex >= cards.length) nextIndex = 0;

    const nextCard = cards[nextIndex];
    if (nextCard) {
      nextCard.focus();
      focusedCardRef.current = nextCard;
      nextCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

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
    <div className="flex h-screen bg-bg text-ink">
      <Rail route={route} />
      <div className="flex min-w-0 flex-1 flex-col pb-14 md:pb-0">
        {!route.startsWith("settings") && !onDashboardRoute && <TopBar q={q} onSearch={setQ} onShortcuts={() => setShowShortcuts(true)} />}
        {onFeedRoute && (
          <Sidebar
            sources={sources} keywords={keywords}
            activeSource={source} activeKeyword={keywordId}
            onSelectSource={setSource} onSelectKeyword={setKeywordId}
            onAddKeyword={addKw}
          />
        )}
        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto" tabIndex={-1}>
          {onDashboardRoute ? (
            <Dashboard />
          ) : onArchiveRoute ? (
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
      <ShortcutsModal isOpen={showShortcuts} onClose={() => setShowShortcuts(false)} />
      <ToastContainer />
    </div>
  );
}
