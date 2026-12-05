import { fireEvent, render, screen } from "@testing-library/react";
import App from "./App";
import { ThemeProvider } from "./lib/theme";
import * as api from "./api";

afterEach(() => vi.restoreAllMocks());

test("initial load failure shows an error with Retry, then recovers", async () => {
  const src = vi.spyOn(api, "getSources")
    .mockRejectedValueOnce(new api.ApiError(500, "boom"))
    .mockResolvedValue({ sources: [], youtube_quota: { projected: 0, limit: 1 } });
  vi.spyOn(api, "listKeywords").mockResolvedValue([]);
  vi.spyOn(api, "getSettings").mockResolvedValue({});
  vi.spyOn(api, "listItems").mockResolvedValue({ items: [], next_cursor: null });
  render(<ThemeProvider><App /></ThemeProvider>);
  expect(await screen.findByRole("alert")).toHaveTextContent(/boom/);
  fireEvent.click(screen.getByText("Retry"));
  expect(await screen.findByLabelText("Search saved items")).toBeInTheDocument();
  expect(src).toHaveBeenCalledTimes(2);
});

test("settings failure still renders the feed (hide_seen defaults to off)", async () => {
  vi.spyOn(api, "getSources").mockResolvedValue({ sources: [], youtube_quota: { projected: 0, limit: 1 } });
  vi.spyOn(api, "listKeywords").mockResolvedValue([]);
  vi.spyOn(api, "getSettings").mockRejectedValue(new api.ApiError(500, "x"));
  const items = vi.spyOn(api, "listItems").mockResolvedValue({ items: [], next_cursor: null });
  render(<ThemeProvider><App /></ThemeProvider>);
  await screen.findByText(/Nothing here yet/);
  expect(items.mock.calls[0][0]).toMatchObject({ unseen: false });
});
