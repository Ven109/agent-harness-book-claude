"""BM25 DocumentIndex + edge-placed `search_docs` tool (Chapter 10).

- `Chunk` / `SearchHit` are plain dataclasses the agent can reason about
  (doc_id, chunk_id, score).
- `DocumentIndex` walks a directory, chunks text files into ~500-token
  pieces with 50-token overlap, and builds a BM25 index over them.
- `RetrievalInterface.as_tools()` exposes a single `search_docs` tool that
  embeds an explicit cost envelope in its output. The envelope — hit count
  and approximate token cost — sits at the end of the result so the model
  can feel the cost of retrieval without us doing any extra work.

`rank_bm25` is imported lazily inside the `DocumentIndex` constructor so
downstream tests that never build an index don't require the optional
dependency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .base import Tool
from .decorator import tool


_TOKEN_RE = re.compile(r"\w+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    chunk_id: int
    text: str


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float


@dataclass
class DocumentIndex:
    """A BM25 index over text files in a directory.

    Chunks each file into `chunk_tokens`-token pieces with `overlap`-token
    overlap between adjacent chunks. Files that can't be decoded as UTF-8
    or are unreadable are skipped.
    """

    root: Path | str
    chunk_tokens: int = 500
    overlap: int = 50
    chunks: list[Chunk] = field(default_factory=list)

    def __post_init__(self) -> None:
        from rank_bm25 import BM25Okapi  # lazy: optional dependency

        self.root = Path(self.root)
        if self.overlap < 0 or self.overlap >= self.chunk_tokens:
            raise ValueError(
                f"overlap must be in [0, chunk_tokens); got "
                f"overlap={self.overlap}, chunk_tokens={self.chunk_tokens}"
            )
        self.chunks = []
        self._build()
        tokenized = [_tokenize(c.text) for c in self.chunks]
        # BM25Okapi rejects empty corpora; guard to surface a clean error
        if not tokenized:
            self._bm25: BM25Okapi | None = None
        else:
            self._bm25 = BM25Okapi(tokenized)

    def _build(self) -> None:
        assert isinstance(self.root, Path)
        if not self.root.exists():
            return
        step = max(1, self.chunk_tokens - self.overlap)
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, PermissionError, OSError):
                continue
            words = text.split()
            if not words:
                continue
            for i, start in enumerate(range(0, len(words), step)):
                chunk_text = " ".join(words[start:start + self.chunk_tokens])
                if not chunk_text.strip():
                    continue
                self.chunks.append(Chunk(
                    doc_id=str(path.relative_to(self.root)),
                    chunk_id=i,
                    text=chunk_text,
                ))

    def search(self, query: str, k: int = 5) -> list[SearchHit]:
        if self._bm25 is None or not self.chunks:
            return []
        tokenized_query = _tokenize(query)
        if not tokenized_query:
            return []
        scores = self._bm25.get_scores(tokenized_query)
        ranked = sorted(enumerate(scores), key=lambda ix: -ix[1])[:k]
        return [
            SearchHit(chunk=self.chunks[i], score=float(s))
            for i, s in ranked if s > 0
        ]


class RetrievalInterface:
    """Wraps a `DocumentIndex` and exposes it as a harness `Tool`."""

    def __init__(self, index: DocumentIndex) -> None:
        self.index = index

    def as_tools(self) -> list[Tool]:
        idx = self.index

        @tool(side_effects={"read"})
        def search_docs(query: str, k: int = 5) -> str:
            """Search the document corpus for chunks matching a query.

            query: keywords or a short sentence describing what you're
                   looking for. BM25 favours keyword overlap; rephrase
                   the query if the first attempt returns nothing useful.
            k: number of hits to return (default 5, max 10, min 1).

            Returns up to k hits — each with `doc_id`, `chunk_id`, `score`
            and the chunk text. Chunks are ~500 tokens each, so budget
            your context before calling with k > 3.

            Output envelope: the final line reports the number of hits and
            an approximate token cost, e.g.
            `[5 hits, ~12500 chars (~3125 tokens)]`.

            Side effects: reads the in-memory index.
            """
            clamped_k = min(max(1, int(k)), 10)
            hits = idx.search(query, k=clamped_k)
            if not hits:
                return "(no results)"

            lines: list[str] = []
            total_chars = 0
            for hit in hits:
                c = hit.chunk
                lines.append(
                    f"\n--- {c.doc_id}#{c.chunk_id} "
                    f"(score={hit.score:.2f}) ---"
                )
                lines.append(c.text)
                total_chars += len(c.text)
            lines.append(
                f"\n[{len(hits)} hits, ~{total_chars} chars "
                f"(~{total_chars // 4} tokens)]"
            )
            return "\n".join(lines)

        return [search_docs]
