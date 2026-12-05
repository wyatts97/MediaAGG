import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

export interface Toast {
  id: number;
  kind: "ok" | "err" | "info";
  text: string;
}

let toastId = 0;
const listeners: Set<(toasts: Toast[]) => void> = new Set();
let toasts: Toast[] = [];

function notify() {
  listeners.forEach((l) => l([...toasts]));
}

export function useToasts() {
  const [list, setList] = useState<Toast[]>(toasts);
  useEffect(() => {
    listeners.add(setList);
    return () => { listeners.delete(setList); };
  }, []);
  return list;
}

export function toast(kind: Toast["kind"], text: string, ms = 4000) {
  const id = ++toastId;
  toasts = [...toasts, { id, kind, text }];
  notify();
  setTimeout(() => {
    toasts = toasts.filter((t) => t.id !== id);
    notify();
  }, ms);
}

export function dismissToast(id: number) {
  toasts = toasts.filter((t) => t.id !== id);
  notify();
}

const KIND_CLASS = {
  ok: "bg-ok/10 border-ok/30 text-ok",
  err: "bg-bad/10 border-bad/30 text-bad",
  info: "bg-accent/10 border-accent/30 text-accent",
};

const ICONS = {
  ok: "✓",
  err: "✕",
  info: "ℹ",
};

function ToastItem({ t, onDismiss }: { t: Toast; onDismiss: (id: number) => void }) {
  return (
    <div
      className={`flex items-start gap-2 rounded-md border px-3 py-2.5 text-sm ${KIND_CLASS[t.kind]} shadow-lg animate-slide-in`}
      role="alert"
    >
      <span className="shrink-0">{ICONS[t.kind]}</span>
      <span className="flex-1">{t.text}</span>
      <button
        onClick={() => onDismiss(t.id)}
        aria-label="Dismiss"
        className="shrink-0 opacity-50 hover:opacity-100 text-lg leading-none"
      >
        ✕
      </button>
    </div>
  );
}

export function ToastContainer() {
  const list = useToasts();
  if (!list.length) return null;
  return createPortal(
    <div
      className="fixed bottom-4 right-4 z-[100] flex flex-col-reverse gap-2 pointer-events-none"
      aria-live="polite"
      aria-atomic="true"
    >
      {list.map((t) => (
        <ToastItem key={t.id} t={t} onDismiss={dismissToast} />
      ))}
    </div>,
    document.body,
  );
}