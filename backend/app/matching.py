"""Keyword rule parsing and matching.

Syntax: case-insensitive, whole-word. Bare words are ANDed, "exact phrase"
must appear as a phrase, -term (or -"phrase") excludes, a leading # is ignored.
"""
import re
import unicodedata
from dataclasses import dataclass

_TOKEN = re.compile(r'(-?)"([^"]*)"|(\S+)')


@dataclass(frozen=True)
class Rule:
    words: tuple[str, ...]
    phrases: tuple[str, ...]
    excluded: tuple[str, ...]


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _clean(term: str) -> str:
    return " ".join(_norm(term).lstrip("#").split())


def parse_rule(text: str) -> Rule:
    words: list[str] = []
    phrases: list[str] = []
    excluded: list[str] = []
    for m in _TOKEN.finditer(text or ""):
        if m.group(3) is None:
            term = _clean(m.group(2))
            if term:
                (excluded if m.group(1) else phrases).append(term)
            continue
        tok = m.group(3)
        neg = tok.startswith("-") and len(tok) > 1
        term = _clean(tok[1:] if neg else tok)
        if term:
            (excluded if neg else words).append(term)
    return Rule(tuple(words), tuple(phrases), tuple(excluded))


def _contains(term: str, text: str) -> bool:
    pattern = r"(?<![\w])" + r"\s+".join(map(re.escape, term.split())) + r"(?![\w])"
    return re.search(pattern, text, re.IGNORECASE | re.UNICODE) is not None


def matches(rule: Rule, text: str | None) -> bool:
    if not text or not (rule.words or rule.phrases):
        return False
    text = _norm(text)
    if any(_contains(t, text) for t in rule.excluded):
        return False
    return all(_contains(t, text) for t in (*rule.words, *rule.phrases))


def search_query(rule: Rule) -> str:
    return " ".join([*rule.words, *(f'"{p}"' for p in rule.phrases)])
