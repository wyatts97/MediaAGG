import { highlightSegments } from "./highlight";

test("highlight matches whole words only", () => {
  const marks = (t: string, r: string[]) => highlightSegments(t, r).filter((s) => s.match).map((s) => s.text);
  expect(marks("Starship launch", ["star"])).toEqual([]);
  expect(marks("A star is born, STAR!", ["star"])).toEqual(["star", "STAR"]);
});
