"""Ranking service — stub that returns mock ranked results.

In production this would load the FAISS index and LTR reranker from artifacts/.
For the Docker demo it returns plausible synthetic results so the full
request flow can be tested end-to-end.
"""
from __future__ import annotations

import random
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="ranking-service")

CATALOG = [
    {"item_id": f"item_{i:05d}", "title": f"Produto {i}", "category": cat, "language": lang}
    for i, (cat, lang) in enumerate(
        [("eletrônicos", "pt"), ("moda", "pt"), ("casa", "pt"),
         ("esportes", "en"), ("beleza", "pt")] * 1000
    )
]


class SearchRequest(BaseModel):
    query: str
    top_k: int = 20


@app.post("/search")
async def search(req: SearchRequest):
    # Shuffle deterministically by query so results are consistent per query
    rng = random.Random(hash(req.query) % (2**32))
    sampled = rng.sample(CATALOG, min(req.top_k, len(CATALOG)))
    results = [
        {"item_id": item["item_id"], "score": round(1.0 - i * 0.05, 3), "title": item["title"]}
        for i, item in enumerate(sampled)
    ]
    return {
        "results": results,
        "latency_ms": {"retrieval_ms": 12.4, "reranking_ms": 1.8, "total_ms": 14.2},
    }


@app.get("/health")
async def health():
    return {"status": "ok", "catalog_size": len(CATALOG)}
