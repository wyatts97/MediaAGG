import { useEffect, useState } from "react";

interface Props {
  q: string;
  onSearch: (q: string) => void;
  onMenu: () => void;
}

export function TopBar({ q, onSearch, onMenu }: Props) {
  const [draft, setDraft] = useState(q);

  // Debounce: push the draft up as `q` 300 ms after the last keystroke.
  useEffect(() => {
    if (draft === q) return;
    const t = setTimeout(() => onSearch(draft), 300);
    return () => clearTimeout(t);
  }, [draft, q, onSearch]);

  return (
    <header className="z-20 flex items-center gap-3 border-b border-line bg-panel px-4 py-2.5">
      <button
        className="rounded-md p-1.5 text-muted hover:bg-line hover:text-ink md:hidden"
        onClick={onMenu}
        aria-label="Open menu"
      >
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <path d="M3 5h14M3 10h14M3 15h14" />
        </svg>
      </button>
      <a href="#/" className="flex items-center gap-1.5 font-bold tracking-tight text-ink">
        <span className="text-accent">◉</span> Aggregator
      </a>
      <input
        type="search"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Search saved items…"
        aria-label="Search saved items"
        className="min-w-0 flex-1 rounded-md border border-line bg-bg px-3 py-1.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
      />
      <a href="#/archive" className="whitespace-nowrap text-sm text-muted hover:text-ink">
        <span aria-hidden>⤓</span> <span className="hidden sm:inline">Archive</span>
      </a>
      <a href="#/settings" className="whitespace-nowrap text-sm text-muted hover:text-ink">
        <span aria-hidden>⚙</span> <span className="hidden sm:inline">Settings</span>
      </a>
    </header>
  );
}
