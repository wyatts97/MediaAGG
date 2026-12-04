export interface Segment { text: string; match: boolean }

const TOKEN = /(-?)"([^"]*)"|(\S+)/g;

/** Words and phrases of a keyword rule, ignoring exclusions (-word, -"phrase"). */
export function ruleTerms(rule: string): string[] {
  const out: string[] = [];
  for (const m of rule.matchAll(TOKEN)) {
    if (m[3] === undefined) {
      const term = m[2].trim();
      if (!m[1] && term) out.push(term);
      continue;
    }
    const tok = m[3];
    if (tok.startsWith("-") && tok.length > 1) continue;
    const term = tok.replace(/^#/, "").trim();
    if (term) out.push(term);
  }
  return out;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Split a title into segments, flagging case-insensitive matches of the rules' terms. */
export function highlightSegments(rawTitle: string, rules: string[]): Segment[] {
  const title = rawTitle.normalize("NFC");
  const terms = Array.from(new Set(rules.flatMap(ruleTerms).map((t) => t.normalize("NFC").toLowerCase())))
    .sort((a, b) => b.length - a.length);
  if (!terms.length) return [{ text: title, match: false }];
  // Whole-word matching, as the backend does.
  const alt = terms.map((t) => escape(t).replace(/\s+/g, "\\s+")).join("|");
  const re = new RegExp(`(?<![\\p{L}\\p{N}_])(?:${alt})(?![\\p{L}\\p{N}_])`, "giu");
  const out: Segment[] = [];
  let last = 0;
  for (const m of title.matchAll(re)) {
    const i = m.index ?? 0;
    if (m[0] === "") continue;
    if (i > last) out.push({ text: title.slice(last, i), match: false });
    out.push({ text: m[0], match: true });
    last = i + m[0].length;
  }
  if (last < title.length) out.push({ text: title.slice(last), match: false });
  return out;
}
