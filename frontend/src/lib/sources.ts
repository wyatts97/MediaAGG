export const SOURCE_ORDER = ["youtube", "reddit", "bluesky", "tiktok", "x"] as const;

export const SOURCE_META: Record<string, { label: string; short: string; bg: string }> = {
  youtube: { label: "YouTube", short: "YT", bg: "bg-yt" },
  reddit: { label: "Reddit", short: "RD", bg: "bg-rd" },
  bluesky: { label: "Bluesky", short: "BS", bg: "bg-bs" },
  tiktok: { label: "TikTok", short: "TT", bg: "bg-tt" },
  x: { label: "X", short: "X", bg: "bg-x" },
};

export const sourceMeta = (name: string) =>
  SOURCE_META[name] ?? { label: name, short: name.slice(0, 2).toUpperCase(), bg: "bg-muted" };
