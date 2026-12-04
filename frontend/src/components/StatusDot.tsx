import type { SourceStatus } from "../api";

const STYLE: Record<SourceStatus, string> = {
  green: "bg-ok",
  yellow: "bg-warn",
  red: "bg-bad",
  setup: "bg-gray-500",
  off: "border border-gray-500 bg-transparent",
};
const TITLE: Record<SourceStatus, string> = {
  green: "Healthy", yellow: "Degraded", red: "Failing", setup: "Needs setup", off: "Off",
};

export function StatusDot({ name, status }: { name: string; status: SourceStatus }) {
  return (
    <span
      data-testid={`dot-${name}`}
      data-status={status}
      title={TITLE[status]}
      className={`inline-block h-2 w-2 shrink-0 rounded-full ${STYLE[status]}`}
    />
  );
}
