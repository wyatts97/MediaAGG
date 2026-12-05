import { useCallback, useEffect, useRef, useState } from "react";
import { archiveItem, getArchiveStatus, hideItem, listItems, markSeen, type Item } from "../api";
import { ItemCard } from "../components/ItemCard";

interface Props {
  source: string | null;
  keywordId: number | null;
  q: string;
  hideSeen: boolean;
  onPlay: (item: Item) => void;
  onCountsChanged?: () => void;
}

export function Feed({ source, keywordId, q, hideSeen, onPlay, onCountsChanged }: Props) {
  const [items, setItems] = useState<Item[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const generation = useRef(0);
  const inFlight = useRef(false);
  const sentinel = useRef<HTMLDivElement>(null);

  const load = useCallback(
    async (after: string | null, reset: boolean) => {
      if (inFlight.current && !reset) return;
      const gen = reset ? ++generation.current : generation.current;
      inFlight.current = true;
      setLoading(true);
      setError(null);
      try {
        const page = await listItems({ source, keyword_id: keywordId, q, unseen: hideSeen, cursor: after });
        if (gen !== generation.current) return;
        setItems((prev) => (reset ? page.items : [...prev, ...page.items]));
        setCursor(page.next_cursor);
      } catch (e) {
        if (gen === generation.current) setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        if (gen === generation.current) {
          inFlight.current = false;
          setLoading(false);
        }
      }
    },
    [source, keywordId, q, hideSeen],
  );

  // Reload from scratch whenever a filter changes.
  useEffect(() => {
    setItems([]);
    setCursor(null);
    void load(null, true);
  }, [load]);

  // Infinite scroll: fetch the next page when the sentinel nears the viewport.
  useEffect(() => {
    const el = sentinel.current;
    if (!el || typeof IntersectionObserver === "undefined" || !cursor) return;
    const io = new IntersectionObserver(
      (es) => { if (es.some((e) => e.isIntersecting)) void load(cursor, false); },
      { root: el.closest("main"), rootMargin: "600px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [cursor, load]);

  const handleSeen = useCallback((id: number) => {
    setItems((prev) => prev.map((i) => (i.id === id ? { ...i, seen: true } : i)));
    markSeen(id).then(() => onCountsChanged?.()).catch(() => {});
  }, [onCountsChanged]);

  const handleHide = useCallback((id: number) => {
    setItems((prev) => prev.filter((i) => i.id !== id));
    hideItem(id).then(() => onCountsChanged?.()).catch(() => {});
  }, [onCountsChanged]);

  const handleArchive = useCallback((id: number) => {
    const set = (status: string) =>
      setItems((prev) => prev.map((i) => (i.id === id ? { ...i, archive_status: status } : i)));
    set("queued");
    archiveItem(id).catch(() => set("none"));
  }, []);

  // Follow in-progress downloads so cards flip to ARCHIVED (or failed) without a reload.
  const pendingIds = items
    .filter((i) => i.archive_status === "queued" || i.archive_status === "downloading")
    .map((i) => i.id)
    .join(",");
  useEffect(() => {
    if (!pendingIds) return;
    const ids = pendingIds.split(",").map(Number);
    const timer = setInterval(() => {
      getArchiveStatus(ids)
        .then((rows) => {
          const byId = new Map(rows.map((r) => [r.id, r]));
          setItems((prev) => prev.map((i) => {
            const r = byId.get(i.id);
            return r && r.archive_status !== i.archive_status
              ? { ...i, archive_status: r.archive_status, archive_error: r.archive_error, media_url: r.media_url }
              : i;
          }));
        })
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [pendingIds]);

  return (
    <div className="px-4 pb-4 pt-1">
      {error && (
        <div role="alert" className="mb-3 flex items-center justify-between rounded-md border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">
          {error}
          <button className="underline" onClick={() => void load(cursor, items.length === 0)}>Retry</button>
        </div>
      )}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
        {items.map((item) => (
          <ItemCard key={item.id} item={item} onSeen={handleSeen} onHide={handleHide}
            onArchive={handleArchive} onPlay={onPlay} />
        ))}
      </div>
      {!loading && !error && items.length === 0 && (
        <p className="py-16 text-center text-muted">Nothing here yet. New matches show up as sources are polled.</p>
      )}
      {loading && <p className="py-6 text-center text-sm text-muted">Loading…</p>}
      <div ref={sentinel} className="h-1" />
    </div>
  );
}
