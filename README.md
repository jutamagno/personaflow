# personaflow

Production-grade personalization platform for multilingual e-commerce.

**Built to solve a real problem**: Global platforms entering emerging markets
(Brazil, Mexico, Argentina) have recommendation and ad systems trained on
English-language data. They perform poorly on new-market users because user
intent in Portuguese isn't just "English translated" — it's structurally different.

`personaflow` integrates four specialized systems into a cohesive platform:

| Service | Repo | What it does |
|---|---|---|
| `ranking-service` | [rankflow](../rankflow) | LLM-distilled semantic ranking with PT/EN support |
| `feature-service` | [driftguard](../driftguard) | Streaming features with online learning and drift detection |
| `uplift-service` | [uplift-engine](../uplift-engine) | Causal uplift modeling for ad optimization |
| Event pipeline | [eventsourced-ml](../eventsourced-ml) | Reproducible, contract-validated event processing |

## Start everything

```bash
make up
# API Gateway:   http://localhost:8000
# Kafka UI:      http://localhost:9000
# Redis Insight: http://localhost:5540
```

## Try it

```bash
# Get ranked results for a user
curl -X POST http://localhost:8000/rank \
  -H "Content-Type: application/json" \
  -d '{"user_id": "u_00042", "query": "fone de ouvido bluetooth", "top_k": 10}'

# Get a bid recommendation
curl -X POST http://localhost:8000/bid \
  -H "Content-Type: application/json" \
  -d '{"user_id": "u_00042", "category": "eletrônicos", "floor_price": 2.5, "user_segment": "young_adult", "device": "mobile"}'

# Check platform health
curl http://localhost:8000/health
```

## Run the demo (no Docker)

```bash
make demo
```

This runs the uplift model comparison and shows:
- Random policy: baseline ROI
- CTR-based targeting: the naive approach
- Uplift-based targeting: causal optimization
- Oracle: theoretical maximum

## Architecture

See [docs/architecture.md](docs/architecture.md) for detailed design decisions (ADRs).

## What this demonstrates

- **Systems thinking**: each service has a defined latency budget; the gateway
  fans out requests in parallel to stay within 50ms p99
- **Causal ML in production**: uplift models, not just CTR prediction
- **Production reliability patterns**: health checks, circuit breakers, graceful degradation
- **Multilingual ML**: Portuguese-first design, explicit cross-lingual handling
- **Event sourcing**: reproducible, auditable data pipeline
- **Online learning**: models update per event, not per day
