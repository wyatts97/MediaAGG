import { render, screen } from "@testing-library/react";
import { Sidebar } from "./Sidebar";
import type { SourceInfo } from "../api";

const src = (name: string, status: SourceInfo["status"], unread = 0): SourceInfo => ({
  name, enabled: status !== "off", status, last_success_at: null, last_error: null,
  unread_count: unread, interval_min: 5,
});

test("Sidebar renders status dots per source", () => {
  const sources = [
    src("youtube", "green", 41), src("reddit", "yellow", 3), src("bluesky", "red"),
    src("tiktok", "setup"), src("x", "off"),
  ];
  render(
    <Sidebar sources={sources} keywords={[{ id: 1, text: "starship", created_at: "" }]}
      activeSource={null} activeKeyword={null} onSelectSource={() => {}}
      onSelectKeyword={() => {}} onAddKeyword={async () => {}} open onClose={() => {}} />,
  );
  expect(screen.getByTestId("dot-reddit")).toHaveAttribute("data-status", "yellow");
  expect(screen.getByTestId("dot-reddit").className).toMatch(/bg-warn/);
  expect(screen.getByTestId("dot-tiktok")).toHaveAttribute("data-status", "setup");
  expect(screen.getByTestId("dot-tiktok").className).toMatch(/bg-gray-500/);
  expect(screen.getByTestId("dot-youtube")).toHaveAttribute("data-status", "green");
  expect(screen.getByTestId("dot-x")).toHaveAttribute("data-status", "off");
  expect(screen.getByText("41")).toBeInTheDocument();
  expect(screen.getByText("starship")).toBeInTheDocument();
  expect(screen.getByText("+ add keyword")).toBeInTheDocument();
});
