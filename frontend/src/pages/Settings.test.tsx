import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Settings } from "./Settings";
import { ToastContainer } from "../components/Toast";
import * as api from "../api";

const SRC = ["youtube", "reddit", "bluesky", "tiktok", "x"];
const settings: api.SettingsMap = {
  ...Object.fromEntries(SRC.map((s) => [`poll_interval_min.${s}`, 15])),
  ...Object.fromEntries(SRC.map((s) => [`source_enabled.${s}`, true])),
  "archive.enabled": true,
  "archive.sources": { youtube: true, tiktok: true, x: true, reddit: false, bluesky: false },
  "archive.max_height": 1080,
  "archive.cap_gb": 500,
  "archive.when_full": "stop",
  "feed.retention_days": 30,
  "feed.hide_seen": false,
  "youtube.api_key": "••••",
  "reddit.client_id": "cid",
  "reddit.client_secret": "",
  "bluesky.handle": "me.bsky.social",
  "bluesky.app_password": "",
  "tiktok.ms_token": "",
};

function setup(projected = 3000) {
  vi.spyOn(api, "getSettings").mockResolvedValue(settings);
  vi.spyOn(api, "getSources").mockResolvedValue({
    sources: SRC.map((name) => ({
      name, enabled: true, status: "green" as const, last_success_at: null,
      last_error: name === "x" ? "boom" : null, unread_count: 0, interval_min: 15,
    })),
    youtube_quota: { projected, limit: 10000 },
  });
  vi.spyOn(api, "listKeywords").mockResolvedValue([{ id: 1, text: "starship", created_at: "" }]);
  vi.spyOn(api, "listXAccounts").mockResolvedValue([]);
  return vi.spyOn(api, "patchSettings").mockResolvedValue(settings);
}

test("shows quota warning when projected > limit", async () => {
  setup(12000);
  render(<Settings />);
  const line = await screen.findByText("12,000 / 10,000 units per day");
  expect(line).toHaveClass("text-bad");
});

test("quota line is not red when under the limit", async () => {
  setup(3000);
  render(<Settings />);
  expect(await screen.findByText("3,000 / 10,000 units per day")).not.toHaveClass("text-bad");
});

test("does not send masked secret unchanged", async () => {
  const patch = setup();
  render(<Settings />);
  const key = await screen.findByLabelText("YouTube API key");
  expect(key).toHaveAttribute("placeholder", "••••");
  fireEvent.click(screen.getByRole("button", { name: "Save YouTube" }));
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
  expect(patch.mock.calls[0][0]).not.toHaveProperty("youtube.api_key");
  expect(patch.mock.calls[0][0]).toMatchObject({ "poll_interval_min.youtube": 15 });

  fireEvent.change(key, { target: { value: "NEWKEY" } });
  fireEvent.click(screen.getByRole("button", { name: "Save YouTube" }));
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(2));
  expect(patch.mock.calls[1][0]).toMatchObject({ "youtube.api_key": "NEWKEY" });
});

test("burner warning visible for X and TikTok", async () => {
  setup();
  render(<Settings />);
  await screen.findByText("Sources");
  expect(await screen.findAllByText("Use a throwaway account — it may get banned.")).toHaveLength(2);
});

test("archive toggles patch archive.sources", async () => {
  const patch = setup();
  render(<Settings />);
  fireEvent.click(await screen.findByLabelText("Archive reddit"));
  await waitFor(() => expect(patch).toHaveBeenCalled());
  expect(patch.mock.calls[0][0]).toEqual({
    "archive.sources": { youtube: true, tiktok: true, x: true, reddit: true, bluesky: false },
  });
});

test("shows backend 400 detail on save error", async () => {
  const patch = setup();
  patch.mockRejectedValue(new api.ApiError(400, "Unknown or protected setting: nope"));
  render(<><Settings /><ToastContainer /></>);
  fireEvent.click(await screen.findByRole("button", { name: "Save YouTube" }));
  expect(await screen.findByText("Unknown or protected setting: nope")).toBeInTheDocument();
});

test("password change shows 401 inline and enforces min length", async () => {
  setup();
  const spy = vi.spyOn(api, "changePassword").mockRejectedValue(new api.ApiError(401, "Current password is incorrect"));
  render(<><Settings /><ToastContainer /></>);
  fireEvent.change(await screen.findByLabelText("Current password"), { target: { value: "oldpass" } });
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: "short" } });
  fireEvent.change(screen.getByLabelText("Confirm new password"), { target: { value: "short" } });
  fireEvent.click(screen.getByRole("button", { name: "Change password" }));
  expect(await screen.findByText("New password must be at least 8 characters")).toBeInTheDocument();
  expect(spy).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: "longenough1" } });
  fireEvent.change(screen.getByLabelText("Confirm new password"), { target: { value: "longenough1" } });
  fireEvent.click(screen.getByRole("button", { name: "Change password" }));
  expect(await screen.findByText("Current password is incorrect")).toBeInTheDocument();
});

test("keyword add and rule syntax help", async () => {
  setup();
  const add = vi.spyOn(api, "addKeyword").mockResolvedValue({ id: 2, text: "moon", created_at: "" });
  render(<Settings />);
  expect(await screen.findByText(/"exact phrase"/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("New keyword"), { target: { value: "moon" } });
  fireEvent.click(screen.getByRole("button", { name: "Add keyword" }));
  await waitFor(() => expect(add).toHaveBeenCalledWith("moon"));
  expect(await screen.findByText("moon")).toBeInTheDocument();
});
