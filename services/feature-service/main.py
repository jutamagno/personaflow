"""Feature service — serves real-time features from Redis.

Falls back to default features when Redis is unavailable or user is unknown.
"""
from __future__ import annotations

import os
import redis
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="feature-service")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True, socket_timeout=1.0)
    return _redis


DEFAULT_FEATURES = {
    "user_ctr_1h": 0.05,
    "item_ctr_1h": 0.05,
    "category_ctr_1h": 0.05,
    "session_length": 1,
}


@app.get("/features/{user_id}")
async def get_features(user_id: str):
    try:
        r = get_redis()
        data = r.hgetall(f"features:user:{user_id}")
        if data:
            return {k: float(v) if "." in str(v) else int(v) for k, v in data.items()}
        return DEFAULT_FEATURES
    except Exception:
        return DEFAULT_FEATURES


@app.get("/health")
async def health():
    try:
        get_redis().ping()
        redis_ok = True
    except Exception:
        redis_ok = False
    return {"status": "ok", "redis": redis_ok}
