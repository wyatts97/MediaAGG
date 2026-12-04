import { useState } from "react";
import { changePassword } from "../../api";
import { FlashMsg, Section, btnCls, errText, inputCls, type Flash } from "./common";

export function SecuritySection() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [flash, setFlash] = useState<Flash>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (next.length < 8) return setFlash({ kind: "err", text: "New password must be at least 8 characters" });
    if (next !== confirm) return setFlash({ kind: "err", text: "New passwords do not match" });
    setBusy(true);
    setFlash(null);
    try {
      await changePassword(current, next);
      setCurrent(""); setNext(""); setConfirm("");
      setFlash({ kind: "ok", text: "Password changed" });
    } catch (err) {
      setFlash({ kind: "err", text: errText(err) });
    } finally {
      setBusy(false);
    }
  }

  const field = (label: string, value: string, set: (v: string) => void, auto: string) => (
    <div>
      <label htmlFor={label} className="mb-1 block text-xs text-muted">{label}</label>
      <input id={label} type="password" autoComplete={auto} value={value} onChange={(e) => set(e.target.value)}
        className={`${inputCls} w-full max-w-sm`} />
    </div>
  );

  return (
    <Section title="Security">
      <form onSubmit={submit} className="space-y-2">
        {field("Current password", current, setCurrent, "current-password")}
        {field("New password", next, setNext, "new-password")}
        {field("Confirm new password", confirm, setConfirm, "new-password")}
        <div className="flex items-center gap-3">
          <button type="submit" className={btnCls} disabled={busy || !current}>Change password</button>
          <FlashMsg flash={flash} />
        </div>
      </form>
    </Section>
  );
}
