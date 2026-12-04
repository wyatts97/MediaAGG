import type { Item } from "./api";

export function makeItem(over: Partial<Item> = {}): Item {
  return {
    id: 1,
    source: "youtube",
    source_id: "abc",
    url: "https://example.com/v/abc",
    title: "Starship flight 12 full replay",
    author: "SpaceChannel",
    published_at: null,
    found_at: new Date(Date.now() - 14 * 60_000).toISOString(),
    media_type: "video",
    thumbnail_url: "https://example.com/t.jpg",
    embed_url: "https://www.youtube.com/embed/abc",
    width: null,
    height: null,
    duration_s: 761,
    seen: false,
    hidden: false,
    archive_status: "none",
    archive_error: null,
    archived_at: null,
    keywords: [{ id: 1, text: "starship" }],
    media_url: null,
    ...over,
  };
}
