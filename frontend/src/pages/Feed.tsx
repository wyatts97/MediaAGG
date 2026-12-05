import { useCallback, useEffect, useRef, useState } from "react";
import { archiveItem, getArchiveStatus, hideItem, listItems, markSeen, type Item } from "../api";
import { ItemCard } from "../components/ItemCard";
import { FeedSkeleton } from "../components/Skeleton";
import { toast } from "../components/Toast";

interface Props {
  source: string | null;
  keywordId: number | null;
  q: string;
  hideSeen: boolean;
  onPlay: (item: Item) => void;
  onCountsChanged?: () => void;
}

type SortOption = "newest" | "oldest" | "duration" | "relevance";
const SORT_OPTIONS: { value: SortOption; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "duration", label: "Duration" },
  { value: "relevance", label: "Relevance" },
];

type DensityOption = "compact" | "comfortable" | "spacious";
const DENSITY_CLASSES: Record<DensityOption, string> = {
  compact: "grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-2",
  comfortable: "grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4",
  spacious: "grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-6",
};

export function Feed({ source, keywordId, q, hideSeen, onPlay, onCountsChanged }: Props) {
  const [items, setItems] = useState<Item[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [initialLoad, setInitialLoad] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // A stale or hand-edited stored value would be sent to the API and refused, so validate it.
  const [sort, setSort] = useState<SortOption>(() => {
    const v = localStorage.getItem("feed.sort");
    return SORT_OPTIONS.some((o) => o.value === v) ? (v as SortOption) : "newest";
  });
  const [density, setDensity] = useState<DensityOption>(() => {
    const v = localStorage.getItem("feed.density");
    return v && v in DENSITY_CLASSES ? (v as DensityOption) : "comfortable";
  });
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const generation = useRef(0);
  const inFlight = useRef(false);
  const sentinel = useRef<HTMLDivElement>(null);

  const load = useCallback(
    async (after: string | null, reset: boolean) => {
      if (inFlight.current && !reset) return;
      const gen = reset ? ++generation.current : generation.current;
      inFlight.current = true;
      if (reset) setLoading(true);
      setError(null);
      try {
        const page = await listItems({ source, keyword_id: keywordId, q, unseen: hideSeen, cursor: after, sort });
        if (gen !== generation.current) return;
        setItems((prev) => (reset ? page.items : [...prev, ...page.items]));
        setCursor(page.next_cursor);
      } catch (e) {
        if (gen === generation.current) setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        if (gen === generation.current) {
          inFlight.current = false;
          setLoading(false);
          setInitialLoad(false);
        }
      }
    },
    [source, keywordId, q, hideSeen, sort],
  );

  // New filter/sort: start over (and drop a selection the user can no longer see).
  useEffect(() => { setItems([]); setCursor(null); setSelectedIds(new Set()); void load(null, true); }, [load]);
  useEffect(() => {
    const el = sentinel.current;
    if (!el || typeof IntersectionObserver === "undefined" || !cursor) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) void load(cursor, false); }, { root: el.closest("main"), rootMargin: "600px" });
    io.observe(el); return () => io.disconnect();
  }, [cursor, load]);
  useEffect(() => { localStorage.setItem("feed.sort", sort); }, [sort]);
  useEffect(() => { localStorage.setItem("feed.density", density); }, [density]);

  const handleSeen = useCallback((id: number) => { setItems((p) => p.map((i) => i.id === id ? { ...i, seen: true } : i)); markSeen(id).then(() => onCountsChanged?.()).catch(() => {}); }, [onCountsChanged]);
  const handleHide = useCallback((id: number) => { setItems((p) => p.filter((i) => i.id !== id)); hideItem(id).then(() => onCountsChanged?.()).catch(() => {}); }, [onCountsChanged]);
  const handleArchive = useCallback((id: number) => { const set = (s: string) => setItems((p) => p.map((i) => i.id === id ? { ...i, archive_status: s } : i)); set("queued"); archiveItem(id).catch(() => set("none")); }, []);

  const toggleSelect = useCallback((id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  // Bulk actions: update only the selected cards, report partial failures, and
  // keep the list in place (no reload, which would drop already-loaded pages).
  const runBulk = useCallback(async (
    verb: string,
    ids: number[],
    call: (id: number) => Promise<unknown>,
  ) => {
    const results = await Promise.allSettled(ids.map((id) => call(id)));
    const failed = results.filter((r) => r.status === "rejected").length;
    const done = ids.length - failed;
    if (failed) toast("err", `${done} ${verb}, ${failed} failed`);
    else toast("ok", `${done} item${done === 1 ? "" : "s"} ${verb}`);
    setSelectedIds(new Set());
    onCountsChanged?.();
    return results;
  }, [onCountsChanged]);

  const handleBulkArchive = useCallback(async () => {
    // Only videos can be archived; others would be refused by the server.
    const ids = items.filter((i) => selectedIds.has(i.id) && i.media_type === "video"
      && i.archive_status !== "done").map((i) => i.id);
    if (!ids.length) { toast("err", "No unarchived videos selected"); return; }
    const sel = new Set(ids);
    setItems((prev) => prev.map((i) => (sel.has(i.id) ? { ...i, archive_status: "queued" } : i)));
    const results = await runBulk("queued for archive", ids, archiveItem);
    const failedIds = new Set(ids.filter((_, n) => results[n].status === "rejected"));
    if (failedIds.size) {
      setItems((prev) => prev.map((i) => (failedIds.has(i.id) ? { ...i, archive_status: "none" } : i)));
    }
  }, [items, selectedIds, runBulk]);

  const handleBulkHide = useCallback(async () => {
    const ids = Array.from(selectedIds);
    if (!ids.length) return;
    setItems((prev) => prev.filter((i) => !selectedIds.has(i.id)));
    await runBulk("hidden", ids, hideItem);
  }, [selectedIds, runBulk]);

  const handleBulkMarkSeen = useCallback(async () => {
    const ids = Array.from(selectedIds);
    if (!ids.length) return;
    setItems((prev) => prev.map((i) => (selectedIds.has(i.id) ? { ...i, seen: true } : i)));
    await runBulk("marked as seen", ids, markSeen);
  }, [selectedIds, runBulk]);

  const pendingIds = items.filter((i) => i.archive_status === "queued" || i.archive_status === "downloading").map((i) => i.id).join(",");
  // Follow queued/downloading archives until they finish.
  useEffect(() => {
    if (!pendingIds) return;
    const ids = pendingIds.split(",").map(Number);
    const t = setInterval(() => {
      getArchiveStatus(ids)
        .then((r) => {
          const m = new Map(r.map((x) => [x.id, x]));
          setItems((p) => p.map((i) => {
            const x = m.get(i.id);
            return x && x.archive_status !== i.archive_status
              ? { ...i, archive_status: x.archive_status, archive_error: x.archive_error, media_url: x.media_url }
              : i;
          }));
        })
        .catch(() => {});
    }, 5000);
    return () => clearInterval(t);
  }, [pendingIds]);

  const gridClass = DENSITY_CLASSES[density];

  return (
    <div className="px-4 pb-4 pt-1">
      {/* Toolbar */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5">
          <label htmlFor="feed-sort" className="text-xs text-muted">Sort</label>
          <select
            id="feed-sort"
            value={sort}
            onChange={(e) => setSort(e.target.value as SortOption)}
            className="rounded-md border border-line bg-panel px-2 py-1 text-sm text-ink focus:outline-none focus:ring-1 focus:ring-accent"
            aria-label="Sort order"
          >
            {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
        <div className="flex items-center gap-1.5">
          <label htmlFor="feed-density" className="text-xs text-muted">Density</label>
          <select
            id="feed-density"
            value={density}
            onChange={(e) => setDensity(e.target.value as DensityOption)}
            className="rounded-md border border-line bg-panel px-2 py-1 text-sm text-ink focus:outline-none focus:ring-1 focus:ring-accent"
            aria-label="Card density"
          >
            <option value="compact">Compact</option>
            <option value="comfortable">Comfortable</option>
            <option value="spacious">Spacious</option>
          </select>
        </div>
      </div>

      {error && (
        <div role="alert" className="mb-3 flex items-center justify-between rounded-md border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">
          {error}
          <button className="underline" onClick={() => void load(cursor, items.length === 0)}>Retry</button>
        </div>
      )}

      {initialLoad ? (
        <FeedSkeleton />
      ) : (
        <>
          {/* Bulk action toolbar */}
          {selectedIds.size > 0 && (
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <button
                onClick={() => handleBulkArchive()}
                className="rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line transition-colors"
                disabled={selectedIds.size === 0}
              >
                Archive {selectedIds.size.toLocaleString()}
              </button>
              <button
                onClick={() => handleBulkHide()}
                className="rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line transition-colors"
                disabled={selectedIds.size === 0}
              >
                Hide {selectedIds.size.toLocaleString()}
              </button>
              <button
                onClick={() => handleBulkMarkSeen()}
                className="rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line transition-colors"
                disabled={selectedIds.size === 0}
              >
                Mark seen {selectedIds.size.toLocaleString()}
              </button>
              <button
                onClick={() => setSelectedIds(new Set())}
                className="rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line transition-colors"
                aria-label="Deselect all"
              >
                Deselect all
              </button>
            </div>
          )}

          <div className={`grid ${gridClass}`}>
            {items.map((item) => (
              <ItemCard
                key={item.id}
                item={item}
                onSeen={handleSeen}
                onHide={handleHide}
                onArchive={handleArchive}
                onPlay={onPlay}
                selected={selectedIds.has(item.id)}
                onToggleSelect={toggleSelect}
              />
            ))}
          </div>
          {!error && items.length === 0 && (
            <div className="py-16 text-center">
              <p className="text-muted mb-2">Nothing here yet.</p>
              <p className="text-xs text-muted">New matches show up as sources are polled.</p>
              <p className="text-xs text-muted mt-1">Try adding a keyword with “+ add keyword” above.</p>
            </div>
          )}
          {loading && !initialLoad && <p className="py-6 text-center text-sm text-muted">Loading more…</p>}
        </>
      )}
      <div ref={sentinel} className="h-1" />
    </div>
  );
}
