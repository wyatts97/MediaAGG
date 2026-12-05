import { useEffect } from "react";
import { createPortal } from "react-dom";

interface ShortcutsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const SHORTCUTS = [
  { key: "/", description: "Focus search" },
  { key: "j / ↓", description: "Next item" },
  { key: "k / ↑", description: "Previous item" },
  { key: "Enter", description: "Play selected video" },
  { key: "Escape", description: "Close player / modal / search" },
  { key: "s", description: "Toggle seen (on focused card)" },
  { key: "h", description: "Hide item (on focused card)" },
  { key: "a", description: "Archive item (on focused card)" },
  { key: "?", description: "Show this help" },
];

export function ShortcutsModal({ isOpen, onClose }: ShortcutsModalProps) {
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="shortcuts-title"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-md rounded-lg border border-line bg-panel p-5 shadow-xl animate-fade-in"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 id="shortcuts-title" className="mb-4 text-lg font-bold text-ink flex items-center gap-2">
          ⌘? Keyboard Shortcuts
        </h2>
        <dl className="space-y-2 text-sm">
          {SHORTCUTS.map(({ key, description }) => (
            <div key={key} className="flex items-center gap-3">
              <kbd className="shrink-0 rounded bg-line px-2 py-0.5 text-[11px] font-mono text-muted">
                {key}
              </kbd>
              <dd className="text-ink">{description}</dd>
            </div>
          ))}
        </dl>
        <button
          onClick={onClose}
          className="mt-5 w-full rounded-md bg-accent px-4 py-1.5 text-sm font-semibold text-bg hover:brightness-110"
          autoFocus
        >
          Got it
        </button>
      </div>
    </div>,
    document.body,
  );
}