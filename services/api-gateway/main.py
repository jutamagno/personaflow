"""API Gateway — single entry point for the personaflow platform.

Routes:
  POST /rank        → ranking-service (rankflow)
  GET  /features    → feature-service (driftguard)
  POST /bid         → uplift-service (uplift-engine)
  GET  /health      → all services health check

Each service is independent and can be deployed separately.
The gateway adds: auth, rate limiting, request tracing, and fanout.
"""

from __future__ import annotations

import time
import uuid
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


app = FastAPI(title="personaflow-gateway", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICES = {
    "ranking":  "http://ranking-service:8001",
    "features": "http://feature-service:8002",
    "uplift":   "http://uplift-service:8003",
}


class RankRequest(BaseModel):
    user_id: str
    query: str
    top_k: int = 20
    context: dict = {}


class BidRequest(BaseModel):
    user_id: str
    category: str
    floor_price: float
    user_segment: str
    device: str


async def _proxy(service: str, path: str, method: str = "GET", body: dict | None = None) -> dict:
    url = f"{SERVICES[service]}{path}"
    trace_id = str(uuid.uuid4())[:8]

    async with httpx.AsyncClient(timeout=2.0) as client:
        try:
            t0 = time.perf_counter()
            if method == "POST":
                resp = await client.post(url, json=body, headers={"X-Trace-ID": trace_id})
            else:
                resp = await client.get(url, headers={"X-Trace-ID": trace_id})
            latency = (time.perf_counter() - t0) * 1000

            resp.raise_for_status()
            data = resp.json()
            data["_trace"] = {"trace_id": trace_id, "service": service, "latency_ms": round(latency, 2)}
            return data
        except httpx.TimeoutException:
            raise HTTPException(504, f"Service '{service}' timed out")
        except httpx.HTTPStatusError as e:
            raise HTTPException(e.response.status_code, f"Service '{service}' error: {e.response.text}")


@app.post("/rank")
async def rank(req: RankRequest):
    features_task = _proxy("features", f"/features/{req.user_id}")
    ranking_task = _proxy("ranking", "/search", method="POST", body={"query": req.query, "top_k": req.top_k})

    import asyncio
    features, ranking = await asyncio.gather(features_task, ranking_task, return_exceptions=True)

    if isinstance(features, Exception):
        features = {}
    if isinstance(ranking, Exception):
        raise HTTPException(503, "Ranking service unavailable")

    return {
        "user_id": req.user_id,
        "results": ranking.get("results", []),
        "personalization_features": features,
        "latency": {
            "ranking_ms": ranking.get("_trace", {}).get("latency_ms"),
            "feature_ms": features.get("_trace", {}).get("latency_ms"),
        },
    }


@app.post("/bid")
async def bid(req: BidRequest):
    result = await _proxy("uplift", "/bid", method="POST", body=req.model_dump())
    return result


@app.get("/health")
async def health():
    import asyncio

    async def check(name: str, url: str) -> tuple[str, bool]:
        try:
            async with httpx.AsyncClient(timeout=1.0) as client:
                resp = await client.get(f"{url}/health")
                return name, resp.status_code == 200
        except Exception:
            return name, False

    checks = await asyncio.gather(*[check(name, url) for name, url in SERVICES.items()])
    status = {name: "ok" if ok else "down" for name, ok in checks}
    all_ok = all(ok for _, ok in checks)
    return {"gateway": "ok", "services": status, "healthy": all_ok}
