# personaflow — Architecture

## Problem

Global e-commerce platforms entering emerging markets (PT, ES, AR) face a cold
start problem: their recommendation and ad systems are trained on English-language
behavioral data and perform poorly on new-market users.

`personaflow` is a personalization platform designed for multilingual markets
from day one: multilingual retrieval, cross-lingual feature computation, and
uplift-based ad targeting that works across different purchase behavior patterns.

## System Architecture

```
                    ┌─────────────────────────────────────────┐
                    │              API Gateway :8000           │
                    │    auth · rate limiting · tracing        │
                    └───────┬──────────────┬──────────────────┘
                            │              │
              ┌─────────────▼──┐    ┌──────▼──────────────┐
              │ Ranking Service│    │  Uplift Service      │
              │    :8001       │    │     :8003            │
              │                │    │                      │
              │ Dense Retrieval│    │ Causal Bid Optimizer │
              │ + LTR Reranker │    │ X-Learner uplift     │
              └────────────────┘    └──────────────────────┘
                            │              │
                    ┌───────▼──────────────▼──────────────────┐
                    │          Feature Service :8002           │
                    │                                          │
                    │  Redis (online features, <5ms)           │
                    │  FeatureDriftMonitor (ADWIN)             │
                    │  OnlineCTRModel (River)                  │
                    └───────────────────┬─────────────────────┘
                                        │
                    ┌───────────────────▼─────────────────────┐
                    │           Kafka (clickstream)            │
                    │                                          │
                    │  EventStore (Parquet, append-only)       │
                    │  SchemaRegistry (contract enforcement)   │
                    └─────────────────────────────────────────┘
```

## Latency Budget

| Operation | Target p50 | Target p99 |
|---|---|---|
| `/rank` (full path) | 25ms | 50ms |
| Dense retrieval | 12ms | 25ms |
| LTR reranking | 1ms | 3ms |
| Feature lookup (Redis) | 1ms | 5ms |
| `/bid` (uplift score) | 3ms | 10ms |

## Design Decisions (ADRs)

### ADR-001: LLM for offline label generation only
Using LLMs at inference time adds 200-500ms per request. We use Claude Haiku
to generate relevance judgments offline, then distill into a LightGBM ranker.
This gives near-LLM quality at sub-5ms latency.

### ADR-002: Online learning over scheduled retraining
Batch retraining on a 24h schedule means models are always 12h stale on average.
River's online learning updates after every event. The cost: slightly lower
accuracy vs. a freshly trained batch model. The benefit: no retraining pipeline,
no stale features.

### ADR-003: X-Learner over direct uplift estimation
The treatment/control imbalance in real ad auctions (win rate ~30-50%) means
T-Learner estimates are noisy for the underrepresented group. X-Learner's
propensity weighting corrects for this.

### ADR-004: Event sourcing as the foundation
All data flows through an append-only event log. Features, training datasets,
and model inputs are derived artifacts. This enables:
- Reproducible training datasets (replay any time window)
- Debugging model regressions (what data did the model see?)
- Schema evolution without data loss

### ADR-005: Portuguese-first multilingual retrieval
Using `paraphrase-multilingual-mpnet-base-v2` (trained on 50+ languages)
instead of English-only models. Explicitly tracks language per item and
applies cross-lingual penalty in the reranker. This reflects the actual
distribution of emerging market product catalogs.
