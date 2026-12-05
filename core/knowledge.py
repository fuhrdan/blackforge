from __future__ import annotations

from ..db.store import Store
from . import embeddings


class KnowledgeBase:
    """Hybrid retrieval: FTS5 bm25 + cosine over hashed embeddings, reciprocal fusion."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def add(self, kind: str, title: str, body: str, source: str = "",
            approved: bool = False) -> str:
        return self.store.add_knowledge(kind, title, body, source,
                                        embeddings.embed(f"{title} {body}"),
                                        int(approved))

    def search(self, query: str, limit: int = 10) -> list[dict]:
        q = embeddings.embed(query)
        lexical = {r["id"]: i for i, r in enumerate(self.store.fts_search(query, limit * 2))}
        scored = []
        for row in self.store.all_embeddings():
            sim = embeddings.cosine(q, row["embedding"])
            scored.append((row["id"], row["title"], row["body"], sim))
        scored.sort(key=lambda r: -r[3])
        fused: dict[str, float] = {}
        for rank, (kid, *_rest) in enumerate(scored[: limit * 3]):
            fused[kid] = fused.get(kid, 0.0) + 1.0 / (60 + rank + 1)
        for kid, rank in lexical.items():
            fused[kid] = fused.get(kid, 0.0) + 1.0 / (60 + rank + 1)
        by_id = {r["id"]: r for r in self.store.all_embeddings()}
        out = []
        for kid, score in sorted(fused.items(), key=lambda kv: -kv[1])[:limit]:
            if kid in by_id:
                out.append({"id": kid, "title": by_id[kid]["title"],
                            "body": by_id[kid]["body"], "score": round(score, 5)})
        return out

    def export(self) -> list[dict]:
        return [dict(r) for r in self.store.all_embeddings()]