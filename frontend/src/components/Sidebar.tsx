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
  open: boolean;
  onClose: () => void;
}

const row = (active: boolean) =>
  `flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-sm transition-colors ${
    active ? "bg-line text-ink" : "text-muted hover:bg-line/60 hover:text-ink"
  }`;

function Count({ n }: { n: number }) {
  if (!n) return null;
  return <span className="rounded-full bg-line px-1.5 text-[11px] tabular-nums text-ink/80">{n}</span>;
}

const heading = "mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted";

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

  const pickSource = (n: string | null) => { p.onSelectSource(n); p.onClose(); };
  const pickKeyword = (id: number | null) => { p.onSelectKeyword(id); p.onClose(); };

  return (
    <>
      {p.open && <div className="fixed inset-0 z-30 bg-black/60 md:hidden" onClick={p.onClose} aria-hidden />}
      <aside
        aria-label="Feeds and keywords"
        className={`fixed inset-y-0 left-0 z-40 w-64 transform overflow-y-auto border-r border-line bg-panel p-3 pt-16 transition-transform
          md:static md:z-0 md:w-56 md:shrink-0 md:translate-x-0 md:pt-3
          ${p.open ? "translate-x-0" : "-translate-x-full"}`}
      >
        <h4 className={`${heading} mt-1`}>Feeds</h4>
        <button className={row(p.activeSource === null)} onClick={() => pickSource(null)}>
          <span>All</span>
          <Count n={total} />
        </button>
        {SOURCE_ORDER.map((name) => {
          const s = byName.get(name);
          return (
            <button key={name} className={row(p.activeSource === name)} onClick={() => pickSource(name)}>
              <span className="flex items-center gap-2">
                <StatusDot name={name} status={s?.status ?? "off"} />
                {sourceMeta(name).label}
              </span>
              <Count n={s?.unread_count ?? 0} />
            </button>
          );
        })}

        <h4 className={`${heading} mt-5`}>Keywords</h4>
        {p.keywords.map((k) => (
          <button
            key={k.id}
            className={row(p.activeKeyword === k.id)}
            onClick={() => pickKeyword(p.activeKeyword === k.id ? null : k.id)}
          >
            <span className="truncate">{k.text}</span>
          </button>
        ))}
        {adding ? (
          <form onSubmit={submit} className="mt-1 px-1">
            <input
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") { setAdding(false); setError(null); } }}
              placeholder="e.g. starship -scrub"
              aria-label="New keyword"
              className="w-full rounded-md border border-line bg-bg px-2 py-1.5 text-sm text-ink placeholder:text-muted/60 focus:border-accent focus:outline-none"
            />
            {error && <p className="mt-1 text-xs text-bad">{error}</p>}
          </form>
        ) : (
          <button className={`${row(false)} !text-accent/90 hover:!text-accent`} onClick={() => setAdding(true)}>
            + add keyword
          </button>
        )}
      </aside>
    </>
  );
}
