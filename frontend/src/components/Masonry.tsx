import type { ReactNode } from "react";
import MasonryCss from "react-masonry-css";

// 1 / 2 / 3 / 4 columns at the sm / md / lg / xl Tailwind breakpoints
// (640 / 768 / 1024 / 1280). react-masonry-css keys are max-widths.
const COLUMNS = { default: 4, 1279: 3, 1023: 2, 767: 1 };

export function Masonry({ children }: { children: ReactNode }) {
  return (
    <MasonryCss breakpointCols={COLUMNS} className="masonry-grid" columnClassName="masonry-col">
      {children}
    </MasonryCss>
  );
}
