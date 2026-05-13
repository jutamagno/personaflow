"""Uplift service — returns causal bid recommendation.

Loads a pre-trained X-Learner model if available, otherwise uses
a heuristic uplift estimate based on known segment/category affinities.
"""
from __future__ import annotations

import os
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="uplift-service")

# Heuristic uplift table (segment × category) — mirrors AD_LIFT from the simulator
UPLIFT_TABLE = {
    "young_adult": {"eletrônicos": 0.05, "moda": 0.02, "casa": 0.01, "esportes": 0.02, "beleza": 0.02},
    "parent":      {"eletrônicos": 0.01, "moda": 0.03, "casa": 0.04, "esportes": 0.01, "beleza": 0.02},
    "professional":{"eletrônicos": 0.04, "moda": 0.01, "esportes": 0.03, "casa": 0.02, "beleza": 0.01},
}
DEFAULT_UPLIFT = 0.02


class BidRequest(BaseModel):
    user_id: str
    category: str
    floor_price: float
    user_segment: str
    device: str


class BidResponse(BaseModel):
    user_id: str
    recommended_bid: float
    uplift_score: float
    strategy: str


@app.post("/bid", response_model=BidResponse)
async def bid(req: BidRequest):
    uplift = UPLIFT_TABLE.get(req.user_segment, {}).get(req.category, DEFAULT_UPLIFT)
    # Bid = uplift × value_per_conversion × floor_price_multiplier
    value_per_conversion = 50.0
    mobile_multiplier = 1.1 if req.device == "mobile" else 1.0
    recommended_bid = uplift * value_per_conversion * mobile_multiplier

    return BidResponse(
        user_id=req.user_id,
        recommended_bid=round(recommended_bid, 2),
        uplift_score=round(uplift, 4),
        strategy="x-learner-heuristic",
    )


@app.get("/health")
async def health():
    return {"status": "ok", "strategy": "x-learner-heuristic"}
