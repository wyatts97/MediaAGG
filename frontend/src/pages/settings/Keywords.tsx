import { useState } from "react";
import { addKeyword, deleteKeyword, type Keyword } from "../../api";
import { FlashMsg, Section, btnCls, errText, inputCls, type Flash } from "./common";

export function KeywordsSection({ initial }: { initial: Keyword[] }) {
  const [keywords, setKeywords] = useState(initial);
  const [text, setText] = useState("");
  const [flash, setFlash] = useState<Flash>(null);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    try {
      const kw = await addKeyword(text.trim());
      setKeywords((k) => [...k, kw]);
      setText("");
      setFlash(null);
    } catch (err) {
      setFlash({ kind: "err", text: errText(err) });
    }
  }
  async function remove(id: number) {
    try {
      await deleteKeyword(id);
      setKeywords((k) => k.filter((x) => x.id !== id));
      setFlash(null);
    } catch (err) {
      setFlash({ kind: "err", text: errText(err) });
    }
  }

  return (
    <Section title="Keywords">
      <ul className="mb-3 flex flex-wrap gap-2">
        {keywords.map((k) => (
          <li key={k.id} className="flex items-center gap-1 rounded-full border border-line bg-bg px-3 py-1 text-sm">
            <span>{k.text}</span>
            <button aria-label={`Delete ${k.text}`} onClick={() => void remove(k.id)}
              className="text-muted hover:text-bad">×</button>
          </li>
        ))}
        {keywords.length === 0 && <li className="text-sm text-muted">No keywords yet.</li>}
      </ul>
      <form onSubmit={add} className="flex gap-2">
        <input aria-label="New keyword" value={text} onChange={(e) => setText(e.target.value)}
          placeholder="Add keyword" className={`${inputCls} flex-1`} />
        <button type="submit" className={btnCls}>Add keyword</button>
      </form>
      <p className="mt-2 text-xs text-muted">
        Rule syntax: <code>"exact phrase"</code>, <code>-exclude</code>, <code>#tag</code>
      </p>
      <div className="mt-1"><FlashMsg flash={flash} /></div>
    </Section>
  );
}
