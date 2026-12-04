import { render, screen } from "@testing-library/react";
import { ItemCard } from "./ItemCard";
import { makeItem } from "../test-fixtures";

const noop = () => {};
const renderCard = (over = {}) =>
  render(<ItemCard item={makeItem(over)} onSeen={noop} onHide={noop} onArchive={noop} onPlay={noop} />);

test("ItemCard highlights matched words", () => {
  const { container } = renderCard({
    title: "Watched the rocket launch from the beach, Starship too",
    keywords: [{ id: 1, text: 'starship "rocket launch" -scrub' }],
  });
  const marks = Array.from(container.querySelectorAll("mark")).map((m) => m.textContent);
  expect(marks).toEqual(["rocket launch", "Starship"]);
});

test("ItemCard hides Archive now for non-video", () => {
  renderCard({ media_type: "text", embed_url: null, thumbnail_url: null });
  expect(screen.queryByText(/archive now/i)).not.toBeInTheDocument();
  expect(screen.getByText(/hide/i)).toBeInTheDocument();
});

test("ItemCard shows Archive now for video", () => {
  renderCard();
  expect(screen.getByText(/archive now/i)).toBeInTheDocument();
});

test("ItemCard uses aspect ratio from width/height", () => {
  renderCard({ width: 1080, height: 1920 });
  expect(screen.getByTestId("media-box").getAttribute("style")).toMatch(/aspect-ratio:\s*1080\s*\/\s*1920/);
});

test("ItemCard defaults: 16/9, TikTok 9/16", () => {
  const { unmount } = renderCard();
  expect(screen.getByTestId("media-box").getAttribute("style")).toMatch(/aspect-ratio:\s*16\s*\/\s*9/);
  unmount();
  renderCard({ source: "tiktok" });
  expect(screen.getByTestId("media-box").getAttribute("style")).toMatch(/aspect-ratio:\s*9\s*\/\s*16/);
});

test("ItemCard shows ARCHIVED badge", () => {
  renderCard({ archive_status: "done", media_url: "/media/1" });
  expect(screen.getByText("ARCHIVED")).toBeInTheDocument();
});
