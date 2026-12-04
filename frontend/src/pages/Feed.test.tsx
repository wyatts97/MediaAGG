import { render, waitFor } from "@testing-library/react";
import { Feed } from "./Feed";
import * as api from "../api";
import { makeItem } from "../test-fixtures";

test("Feed passes unseen=1 when hide_seen is on and renders items", async () => {
  const spy = vi.spyOn(api, "listItems").mockResolvedValue({ items: [makeItem()], next_cursor: null });
  const { findByText } = render(
    <Feed source="youtube" keywordId={null} q="" hideSeen onPlay={() => {}} />,
  );
  await findByText(/full replay/);
  await waitFor(() => expect(spy).toHaveBeenCalled());
  expect(spy.mock.calls[0][0]).toMatchObject({ source: "youtube", unseen: true });
});
