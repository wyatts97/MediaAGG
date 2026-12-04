import { useCallback, useEffect, useState } from "react";
import { listItems, type Item } from "../api";
import { formatDuration, relativeTime } from "../lib/format";
import { sourceMeta } from "../lib/sources";

const PAGE = 40;
const act = "rounded px-2 py-1 text-xs text-muted transition-colors hover:bg-line hover:text-ink";

/** Every video saved to the archive: play it here or download the file. */
export function Archive({ q, onPlay }: { q: string; onPlay: (item: Item) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (after: string | null) => {
    setLoading(true); setError(null);
    try {
      const page = await listItems({ archived: true, q, cursor: after, limit: PAGE });
      setItems((prev) => (after ? [...prev, ...page.items] : page.items));
      setCursor(page.next_cursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the archive");
    } finally {
      setLoading(false);
    }
  }, [q]);

  useEffect(() => { void load(null); }, [load]);

  return (
    <div className="p-4">
      <div className="mb-4 flex items-baseline gap-3">
        <h1 className="text-lg font-bold">Archive</h1>
        <span className="text-sm text-muted">
          {q.trim() ? `Saved videos matching “${q.trim()}”` : "Saved videos, newest first"}
        </span>
      </div>
      {error && <p className="mb-3 text-sm text-bad">{error}</p>}
      {!loading && !error && items.length === 0 && (
        <p className="text-sm text-muted">
          Nothing archived yet. Turn on auto-archive in Settings or use “Archive now” on a video in the feed.
        </p>
      )}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-3.5">
        {items.map((item) => <ArchiveCard key={item.id} item={item} onPlay={onPlay} />)}
      </div>
      {cursor && (
        <div className="mt-4 text-center">
          <button className="rounded-md border border-line px-4 py-1.5 text-sm hover:bg-line"
            disabled={loading} onClick={() => void load(cursor)}>
            {loading ? "Loading…" : "Load more"}
          </button>
        </div>
      )}
    </div>
  );
}

function ArchiveCard({ item, onPlay }: { item: Item; onPlay: (item: Item) => void }) {
  const meta = sourceMeta(item.source);
  return (
    <article className="flex flex-col rounded-lg border border-line bg-panel p-2">
      <button onClick={() => onPlay(item)} aria-label={`Play ${item.title ?? "video"}`}
        className="group relative aspect-video w-full overflow-hidden rounded-md bg-gradient-to-br from-[#2a3142] to-[#1b2030]">
        {item.thumbnail_url ? (
          <img src={item.thumbnail_url} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" />
        ) : (
          // No thumbnail: show the first frame of the saved file.
          <video src={`${item.media_url}#t=0.5`} preload="metadata" muted className="absolute inset-0 h-full w-full object-cover" />
        )}
        <span className="absolute inset-0 flex items-center justify-center bg-black/0 transition group-hover:bg-black/30">
          <span className="rounded-full bg-black/70 px-4 py-2 text-lg opacity-80 group-hover:opacity-100">▶</span>
        </span>
        {item.duration_s != null && (
          <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1 text-[11px] tabular-nums">
            {formatDuration(item.duration_s)}
          </span>
        )}
      </button>
      <h3 className="mt-2 line-clamp-2 break-words text-sm font-semibold leading-snug">{item.title || "(untitled)"}</h3>
      <div className="mt-0.5 flex items-center gap-1.5 text-xs text-muted">
        <span className={`rounded px-1.5 text-[11px] font-semibold text-black ${meta.bg}`}>{meta.short}</span>
        {item.author && <span className="truncate">{item.author}</span>}
        {item.archived_at && <span className="shrink-0">· saved {relativeTime(item.archived_at)}</span>}
      </div>
      <div className="mt-auto flex flex-wrap gap-0.5 border-t border-line/60 pt-1.5">
        <button className={act} onClick={() => onPlay(item)}>▶ Play</button>
        <a className={act} href={`${item.media_url}?download=1`} download>⤓ Download</a>
        {item.url && <a className={act} href={item.url} target="_blank" rel="noreferrer noopener">↗ Original</a>}
      </div>
    </article>
  );
}
