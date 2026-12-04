import { useEffect } from "react";
import type { Item } from "../api";

/** A plain video file (e.g. X's video.twimg.com MP4s) plays in <video>, not an iframe. */
export function isDirectVideo(url: string | null): boolean {
  if (!url) return false;
  try {
    const u = new URL(url, window.location.href);
    return u.hostname === "video.twimg.com" || /\.(mp4|webm|mov|m4v)$/i.test(u.pathname);
  } catch {
    return false;
  }
}

export function Player({ item, onClose }: { item: Item; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Callers link out themselves when there is nothing to play.
  if (!item.media_url && !item.embed_url) return null;

  const vertical = (!!item.width && !!item.height && item.height > item.width) || item.source === "tiktok";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={item.title ?? "Player"}
      onClick={onClose}
    >
      <div
        className={`relative w-full overflow-hidden rounded-lg border border-line bg-black ${vertical ? "max-w-sm" : "max-w-4xl"}`}
        style={{ aspectRatio: vertical ? "9 / 16" : "16 / 9", maxHeight: "90vh" }}
        onClick={(e) => e.stopPropagation()}
      >
        {item.media_url || isDirectVideo(item.embed_url) ? (
          <video src={item.media_url ?? item.embed_url!} controls autoPlay playsInline
            poster={item.media_url ? undefined : item.thumbnail_url ?? undefined}
            className="h-full w-full bg-black" />
        ) : (
          <iframe
            src={item.embed_url!}
            title={item.title ?? "Embedded player"}
            className="h-full w-full"
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
          />
        )}
      </div>
      <button
        onClick={onClose}
        aria-label="Close player"
        className="absolute right-4 top-4 rounded-full bg-panel px-3 py-1 text-ink hover:bg-line"
      >
        ✕
      </button>
    </div>
  );
}
