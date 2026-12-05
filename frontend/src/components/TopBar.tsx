import { useEffect, useState } from "react";
import { useTheme } from "../lib/theme";

interface Props {
  q: string;
  onSearch: (q: string) => void;
  /** Unused since the drawer became a chip row; kept for callers. */
  onMenu?: () => void;
  onShortcuts?: () => void;
}

const THEME_LABELS: Record<string, string> = {
  dark: "Dark",
  light: "Light",
  system: "System",
};

const THEME_ICONS: Record<string, string> = {
  dark: "☾",
  light: "☀",
  system: "⛶",
};

export function TopBar({ q, onSearch, onShortcuts }: Props) {
  const [draft, setDraft] = useState(q);
  const { theme, resolvedTheme, setTheme } = useTheme();

  // Debounce: push the draft up as `q` 300 ms after the last keystroke.
  useEffect(() => {
    if (draft === q) return;
    const t = setTimeout(() => onSearch(draft), 300);
    return () => clearTimeout(t);
  }, [draft, q, onSearch]);

  return (
    <header className="px-4 pb-2 pt-3">
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <input
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Search…"
            aria-label="Search saved items"
            className="w-full rounded-lg bg-panel px-10 py-2 text-sm text-ink placeholder:text-muted focus:outline-none focus:ring-1 focus:ring-accent"
          />
          <kbd className="absolute left-3 top-1/2 -translate-y-1/2 text-[10px] text-muted/60">/</kbd>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => setTheme(theme === "dark" ? "light" : theme === "light" ? "system" : "dark")}
            aria-label={`Theme: ${THEME_LABELS[theme]} (click to cycle)`}
            title={`Theme: ${THEME_LABELS[theme]}`}
            className="rounded-lg bg-panel px-3 py-2 text-sm text-ink hover:bg-line transition-colors"
          >
            {THEME_ICONS[theme]}
          </button>
          {onShortcuts && (
            <button
              onClick={onShortcuts}
              aria-label="Keyboard shortcuts"
              title="Keyboard shortcuts (?)"
              className="rounded-lg bg-panel px-3 py-2 text-sm text-ink hover:bg-line transition-colors"
            >
              ⌘?
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
