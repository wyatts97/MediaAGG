import { act, fireEvent, render, screen } from "@testing-library/react";
import { TopBar } from "./TopBar";

test("TopBar debounces search by 300ms", () => {
  vi.useFakeTimers();
  const onSearch = vi.fn();
  render(<TopBar q="" onSearch={onSearch} onMenu={() => {}} />);
  fireEvent.change(screen.getByLabelText("Search saved items"), { target: { value: "star" } });
  act(() => { vi.advanceTimersByTime(299); });
  expect(onSearch).not.toHaveBeenCalled();
  act(() => { vi.advanceTimersByTime(2); });
  expect(onSearch).toHaveBeenCalledWith("star");
  vi.useRealTimers();
});
