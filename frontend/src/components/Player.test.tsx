import { render } from "@testing-library/react";
import { Player } from "./Player";
import { makeItem } from "../test-fixtures";

test("Player prefers local media_url over embed", () => {
  const { container } = render(
    <Player item={makeItem({ media_url: "/media/1", archive_status: "done" })} onClose={() => {}} />,
  );
  const video = container.querySelector("video");
  expect(video).not.toBeNull();
  expect(video!.getAttribute("src")).toBe("/media/1");
  expect(container.querySelector("iframe")).toBeNull();
});

test("Player falls back to embed iframe", () => {
  const { container } = render(<Player item={makeItem()} onClose={() => {}} />);
  expect(container.querySelector("video")).toBeNull();
  expect(container.querySelector("iframe")!.getAttribute("src")).toBe("https://www.youtube.com/embed/abc");
});

test("Player plays a direct MP4 embed (X) in <video>", () => {
  const { container } = render(
    <Player item={makeItem({ source: "x", embed_url: "https://video.twimg.com/ext_tw_video/1/pu/vid/720x1280/a.mp4?tag=12" })}
      onClose={() => {}} />,
  );
  expect(container.querySelector("iframe")).toBeNull();
  expect(container.querySelector("video")!.getAttribute("src")).toContain("video.twimg.com");
});

test("Player streams TikTok through the server, not the TikTok embed", () => {
  const { container } = render(
    <Player item={makeItem({ id: 7, source: "tiktok", embed_url: "https://www.tiktok.com/embed/v2/123" })}
      onClose={() => {}} />,
  );
  expect(container.querySelector("iframe")).toBeNull();
  expect(container.querySelector("video")!.getAttribute("src")).toBe("/api/items/7/stream");
});
