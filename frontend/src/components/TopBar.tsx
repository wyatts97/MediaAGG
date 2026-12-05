import { useEffect, useState } from "react";

interface Props {
  q: string;
  onSearch: (q: string) => void;
  /** Unused since the drawer became a chip row; kept for callers. */
  onMenu?: () => void;
}

export function TopBar({ q, onSearch }: Props) {
  const [draft, setDraft] = useState(q);

  // Debounce: push the draft up as `q` 300 ms after the last keystroke.
  useEffect(() => {
    if (draft === q) return;
    const t = setTimeout(() => onSearch(draft), 300);
    return () => clearTimeout(t);
  }, [draft, q, onSearch]);

  return (
    <header className="px-4 pb-2 pt-3">
      <input
        type="search"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Search…"
        aria-label="Search saved items"
        className="w-full rounded-lg bg-panel px-3 py-2 text-sm text-ink placeholder:text-muted focus:outline-none focus:ring-1 focus:ring-accent"
      />
    </header>
  );
}
