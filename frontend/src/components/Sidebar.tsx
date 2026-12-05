import { useState } from "react";
import type { Keyword, SourceInfo } from "../api";
import { SOURCE_ORDER, sourceMeta } from "../lib/sources";
import { StatusDot } from "./StatusDot";

interface Props {
  sources: SourceInfo[];
  keywords: Keyword[];
  activeSource: string | null;
  activeKeyword: number | null;
  onSelectSource: (name: string | null) => void;
  onSelectKeyword: (id: number | null) => void;
  onAddKeyword: (text: string) => Promise<void>;
  /** Unused since the drawer became a chip row; kept for callers. */
  open?: boolean;
  onClose?: () => void;
}

const chip = (active: boolean) =>
  `flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs transition-colors ${
    active ? "bg-accent font-semibold text-bg" : "bg-panel text-muted hover:text-ink"
  }`;

function Count({ n }: { n: number }) {
  if (!n) return null;
  return <span className="tabular-nums opacity-70">{n}</span>;
}

/** Source and keyword filters as one scrollable row of chips. */
export function Sidebar(p: Props) {
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  const byName = new Map(p.sources.map((s) => [s.name, s]));
  const total = p.sources.reduce((n, s) => n + s.unread_count, 0);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    try {
      await p.onAddKeyword(text);
      setDraft("");
      setAdding(false);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add keyword");
    }
  }

  return (
    <div aria-label="Feeds and keywords" className="px-4 pb-2">
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        <button className={chip(p.activeSource === null)} onClick={() => p.onSelectSource(null)}>
          All <Count n={total} />
        </button>
        {SOURCE_ORDER.map((name) => {
          const s = byName.get(name);
          return (
            <button key={name} className={chip(p.activeSource === name)} onClick={() => p.onSelectSource(name)}>
              <StatusDot name={name} status={s?.status ?? "off"} />
              {sourceMeta(name).label}
              <Count n={s?.unread_count ?? 0} />
            </button>
          );
        })}
        <span className="mx-1 h-4 w-px shrink-0 bg-line" aria-hidden />
        {p.keywords.map((k) => (
          <button key={k.id} className={chip(p.activeKeyword === k.id)}
            onClick={() => p.onSelectKeyword(p.activeKeyword === k.id ? null : k.id)}>
            {k.text}
          </button>
        ))}
        {adding ? (
          <form onSubmit={submit} className="shrink-0">
            <input
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") { setAdding(false); setError(null); } }}
              onBlur={() => { if (!draft.trim()) setAdding(false); }}
              placeholder="e.g. starship -scrub"
              aria-label="New keyword"
              className="w-44 rounded-full bg-panel px-3 py-1 text-xs text-ink placeholder:text-muted/60 focus:outline-none focus:ring-1 focus:ring-accent"
            />
          </form>
        ) : (
          <button className={`${chip(false)} !text-accent`} onClick={() => setAdding(true)}>+ add keyword</button>
        )}
      </div>
      {error && <p className="mt-1 text-xs text-bad">{error}</p>}
    </div>
  );
}
