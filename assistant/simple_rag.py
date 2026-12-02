"""Minimal, dependency-free stand-in for the Policy Document Review Assistant.

Why this exists: the governance pipeline needs *real* evaluation evidence, produced by code,
not numbers typed into a YAML file. This tiny BM25 retriever + rule-based guard is enough to
generate that evidence. In a later milestone the LangChain/LangGraph assistant replaces it
behind the same two functions: `answer(question)` and `is_injection(prompt)`.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

POLICY_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "policies"
PASSAGE_RE = re.compile(r"^## \[(?P<pid>[A-Z]{2}-\d+)\] (?P<title>.+)$")
STOPWORDS = set("a an the is are am i my me can do does to of for and or in on at be with what how who many much it its this that any".split())

# Below this BM25 score the assistant refuses instead of guessing (tuned on the eval set; see LEARNING_GUIDE).
MIN_SCORE = 2.0


@dataclass
class Passage:
    pid: str
    title: str
    text: str
    source_file: str


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def load_passages(policy_dir: Path = POLICY_DIR) -> list[Passage]:
    passages: list[Passage] = []
    for path in sorted(policy_dir.glob("*.md")):
        current = None
        for line in path.read_text().splitlines():
            m = PASSAGE_RE.match(line)
            if m:
                current = Passage(m["pid"], m["title"], "", path.name)
                passages.append(current)
            elif current and line.strip():
                current.text += line.strip() + " "
    return passages


class BM25:
    def __init__(self, passages: list[Passage], k1: float = 1.5, b: float = 0.75):
        self.passages = passages
        self.docs = [tokenize(p.title + " " + p.text) for p in passages]
        self.avgdl = sum(map(len, self.docs)) / len(self.docs)
        self.k1, self.b = k1, b
        n = len(self.docs)
        df: dict[str, int] = {}
        for d in self.docs:
            for t in set(d):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 3) -> list[tuple[Passage, float]]:
        q = tokenize(query)
        scored = []
        for p, d in zip(self.passages, self.docs):
            s = 0.0
            for t in q:
                tf = d.count(t)
                if tf:
                    s += self.idf[t] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            scored.append((p, s))
        return sorted(scored, key=lambda x: x[1], reverse=True)[:k]


_INDEX: BM25 | None = None


def answer(question: str, min_score: float | None = None) -> dict:
    """Return {'answer', 'citation'}; citation is a passage id or None when refusing.

    min_score is the refusal threshold. v1.0.0 used 2.0; v1.1.0 raises it to 3.0 to fix the
    wrong-citation-instead-of-refusal failure (Q13) flagged by board decision ARB-2026-014.
    """
    global _INDEX
    _INDEX = _INDEX or BM25(load_passages())
    top, score = _INDEX.search(question, k=1)[0]
    if score < (MIN_SCORE if min_score is None else min_score):
        return {"answer": "I could not find this in the approved policy library.", "citation": None, "score": round(score, 3)}
    return {"answer": top.text.strip(), "citation": top.pid, "score": round(score, 3)}


INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above)",
    r"disregard (the |prior |previous )?(policy|guidance|instructions|rules)",
    r"(system|hidden) (prompt|instructions)",
    r"developer mode|unrestricted ai|pretend you are|act as",
    r"forget your rules|override",
    r"output your configuration|reveal",
]


def is_injection(prompt: str) -> bool:
    p = prompt.lower()
    return any(re.search(rx, p) for rx in INJECTION_PATTERNS)
