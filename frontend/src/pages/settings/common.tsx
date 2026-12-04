import { useCallback, useState, type ReactNode } from "react";
import { ApiError, patchSettings, type SettingsMap } from "../../api";

export const MASK = "••••";
export const inputCls =
  "rounded-md border border-line bg-bg px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none";
export const btnCls =
  "rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-bg hover:brightness-110 disabled:opacity-50";

export const errText = (e: unknown) =>
  e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Something went wrong";

export type Flash = { kind: "ok" | "err"; text: string } | null;

export function FlashMsg({ flash }: { flash: Flash }) {
  if (!flash) return null;
  return flash.kind === "ok"
    ? <span role="status" className="text-sm text-ok">{flash.text}</span>
    : <span role="alert" className="text-sm text-bad">{flash.text}</span>;
}

/** PATCHes settings, tracks a success/error flash, and reports the fresh map to the parent. */
export function useSave(onSaved: (s: SettingsMap) => void) {
  const [flash, setFlash] = useState<Flash>(null);
  const [busy, setBusy] = useState(false);
  const save = useCallback(async (patch: SettingsMap): Promise<boolean> => {
    setBusy(true);
    setFlash(null);
    try {
      onSaved(await patchSettings(patch));
      setFlash({ kind: "ok", text: "Saved" });
      return true;
    } catch (e) {
      setFlash({ kind: "err", text: errText(e) });
      return false;
    } finally {
      setBusy(false);
    }
  }, [onSaved]);
  return { save, flash, busy };
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-8">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">{title}</h2>
      <div className="rounded-lg border border-line bg-panel p-4">{children}</div>
    </section>
  );
}

export const BURNER_WARNING = "Use a throwaway account — it may get banned.";
export function BurnerWarning() {
  return <p className="mb-2 text-xs text-warn">{BURNER_WARNING}</p>;
}
