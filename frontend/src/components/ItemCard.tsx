import { useEffect, useMemo, useRef } from "react";
import type { Item } from "../api";
import { formatDuration, relativeTime } from "../lib/format";
import { highlightSegments } from "../lib/highlight";
import { sourceMeta } from "../lib/sources";

interface Props {
  item: Item;
  onSeen: (id: number) => void;
  onHide: (id: number) => void;
  onArchive: (id: number) => void;
  onPlay: (item: Item) => void;
}

function aspect(item: Item): string {
  if (item.width && item.height) return `${item.width} / ${item.height}`;
  return item.source === "tiktok" ? "9 / 16" : "16 / 9";
}

const act = "rounded px-1.5 py-0.5 text-xs text-muted transition-colors hover:bg-line hover:text-ink";
const badge = "rounded bg-ok/80 px-1.5 text-[10px] font-semibold text-black";

export function ItemCard({ item, onSeen, onHide, onArchive, onPlay }: Props) {
  const ref = useRef<HTMLElement>(null);
  const meta = sourceMeta(item.source);
  const isVideo = item.media_type === "video";
  const hasMedia = item.media_type !== "text" && (!!item.thumbnail_url || isVideo);
  const archived = item.archive_status === "done";
  const archiving = item.archive_status === "queued" || item.archive_status === "downloading";
  const playable = isVideo && !!(item.media_url || item.embed_url || item.url);

  // Play inline when there is a local file or embed; otherwise link out.
  const play = () => {
    if (item.media_url || item.embed_url) onPlay(item);
    else if (item.url) window.open(item.url, "_blank", "noopener,noreferrer");
  };

  // Mark seen once the card is 50% visible.
  useEffect(() => {
    if (item.seen || typeof IntersectionObserver === "undefined" || !ref.current) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          io.disconnect();
          onSeen(item.id);
        }
      },
      { threshold: 0.5 },
    );
    io.observe(ref.current);
    return () => io.disconnect();
  }, [item.id, item.seen, onSeen]);

  const segments = useMemo(
    () => highlightSegments(item.title ?? "", item.keywords.map((k) => k.text)),
    [item.title, item.keywords],
  );

  return (
    <article
      ref={ref}
      className={`mb-3.5 break-inside-avoid rounded-lg border border-line bg-panel p-2 transition-opacity ${
        item.seen ? "opacity-70 hover:opacity-100" : ""
      }`}
    >
      {hasMedia && (
        <div
          data-testid="media-box"
          style={{ aspectRatio: aspect(item) }}
          className="relative w-full overflow-hidden rounded-md bg-gradient-to-br from-[#2a3142] to-[#1b2030]"
        >
          {item.thumbnail_url && (
            <img src={item.thumbnail_url} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" />
          )}
          {archived && <span className={`absolute left-1.5 top-1.5 ${badge}`}>ARCHIVED</span>}
          {item.duration_s != null && (
            <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1 text-[11px] tabular-nums">
              {formatDuration(item.duration_s)}
            </span>
          )}
          {playable && (
            <button
              onClick={play}
              aria-label="Play video"
              className="absolute inset-0 flex items-center justify-center bg-black/0 opacity-0 transition hover:bg-black/30 hover:opacity-100 focus-visible:opacity-100"
            >
              <span className="rounded-full bg-black/70 px-4 py-2 text-lg">▶</span>
            </button>
          )}
        </div>
      )}
      {!hasMedia && archived && <span className={`mb-1 inline-block ${badge}`}>ARCHIVED</span>}
      {item.title && (
        <h3 className="mb-0.5 mt-2 break-words text-sm font-semibold leading-snug">
          {segments.map((s, i) =>
            s.match ? (
              <mark key={i} className="rounded-sm bg-accent/20 px-0.5 text-white">{s.text}</mark>
            ) : (
              <span key={i}>{s.text}</span>
            ),
          )}
        </h3>
      )}
      <div className="flex items-center gap-1.5 text-xs text-muted">
        <span className={`rounded px-1.5 text-[11px] font-semibold text-black ${meta.bg}`}>{meta.short}</span>
        {item.author && <span className="truncate">{item.author}</span>}
        <span className="shrink-0">· {relativeTime(item.found_at)}</span>
      </div>
      <div className="mt-1.5 flex flex-wrap gap-0.5 border-t border-line/60 pt-1.5">
        {playable && <button className={act} onClick={play}>▶ Play</button>}
        {isVideo && !archived && (
          <button className={act} onClick={() => onArchive(item.id)} disabled={archiving}>
            {archiving ? "⤓ Archiving…" : "⤓ Archive now"}
          </button>
        )}
        <button className={act} onClick={() => onHide(item.id)}>✕ Hide</button>
        {item.url && (
          <a className={act} href={item.url} target="_blank" rel="noreferrer noopener">↗ Open original</a>
        )}
      </div>
    </article>
  );
}
