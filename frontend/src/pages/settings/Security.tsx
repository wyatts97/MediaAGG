import { useState } from "react";
import { changePassword } from "../../api";
import { Section, btnCls, inputCls } from "./common";
import { toast } from "../../components/Toast";

export function SecuritySection() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (next.length < 8) return toast("err", "New password must be at least 8 characters");
    if (next !== confirm) return toast("err", "New passwords do not match");
    setBusy(true);
    try {
      await changePassword(current, next);
      setCurrent(""); setNext(""); setConfirm("");
      toast("ok", "Password changed");
    } catch (err) {
      toast("err", err instanceof Error ? err.message : "Failed to change password");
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
        <button type="submit" className={btnCls} disabled={busy || !current}>Change password</button>
      </form>
    </Section>
  );
}
