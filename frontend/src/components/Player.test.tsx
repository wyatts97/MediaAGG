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
