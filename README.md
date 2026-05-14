# personaflow

[![CI](https://github.com/jutamagno/personaflow/actions/workflows/ci.yml/badge.svg)](https://github.com/jutamagno/personaflow/actions/workflows/ci.yml)

Production-grade personalization platform for multilingual e-commerce.

**Built to solve a real problem:** Global platforms entering emerging markets (Brazil, Mexico, Argentina) have recommendation and ad systems trained on English-language data. They perform poorly on new-market users because user intent in Portuguese isn't just "English translated" — it's structurally different.

`personaflow` integrates four specialized services into a cohesive platform with a unified API gateway:

| Service | Upstream repo | What it does |
|---|---|---|
| `ranking-service` | [rankflow](../rankflow) | LLM-distilled semantic ranking with PT/EN support |
| `feature-service` | [driftguard](../driftguard) | Streaming features with online learning and drift detection |
| `uplift-service` | [uplift-engine](../uplift-engine) | Causal uplift modeling for ad bid optimization |
| Event pipeline | [eventsourced-ml](../eventsourced-ml) | Reproducible, contract-validated event processing |

---

## Architecture

```
                    ┌──────────────────────────────────┐
                    │         API Gateway :9100         │
                    │  auth · rate-limit · trace-id     │
                    │  timeout: 2s per service          │
                    └────┬──────────┬──────────┬────────┘
                         │parallel  │fanout    │
              ┌──────────▼───┐  ┌───▼──────┐  ┌▼──────────────┐
              │ ranking-svc  │  │feature-  │  │ uplift-svc    │
              │    :9101     │  │svc :9102 │  │    :9103      │
              │   rankflow   │  │driftguard│  │uplift-engine  │
              └──────────────┘  └──────────┘  └───────────────┘
                                     │
                              ┌──────▼──────┐
                              │    Redis    │
                              │  (internal) │
                              └─────────────┘

Kafka broker exposed on host port 9093 (internal port 9092)
Kafka UI: :9000
```

The gateway fans out `POST /rank` requests to ranking and feature services in parallel (`asyncio.gather`) to stay within the 50ms p99 latency budget.

---

## Prerequisites

- Docker + Docker Compose
- The service repos cloned as siblings (see [Setup](#setup))

```
projects/
├── personaflow/     ← this repo
├── rankflow/
├── driftguard/
├── uplift-engine/
└── eventsourced-ml/
```

---

## Setup

```bash
# Clone all repos as siblings
git clone https://github.com/jutamagno/rankflow
git clone https://github.com/jutamagno/driftguard
git clone https://github.com/jutamagno/uplift-engine
git clone https://github.com/jutamagno/eventsourced-ml
git clone https://github.com/jutamagno/personaflow
cd personaflow
```

---

## Quick start

```bash
# Start all services (builds Docker images from the sibling repos)
make up

# Wait for health checks to pass (~30s), then:

# Get ranked results for a user
curl -X POST http://localhost:9100/rank \
  -H "Content-Type: application/json" \
  -d '{"user_id": "u_00042", "query": "fone de ouvido bluetooth", "top_k": 10}'

# Get a bid recommendation
curl -X POST http://localhost:9100/bid \
  -H "Content-Type: application/json" \
  -d '{"user_id": "u_00042", "category": "eletrônicos", "floor_price": 2.5, "user_segment": "young_adult", "device": "mobile"}'

# Check platform health (aggregates all services)
curl http://localhost:9100/health
```

---

## Service ports

| Service | Host port | Container port | Description |
|---|---|---|---|
| API Gateway | `9100` | `8000` | Single entry point |
| ranking-service | `9101` | `8001` | rankflow `/search` |
| feature-service | `9102` | `8002` | driftguard features + drift |
| uplift-service | `9103` | `8003` | uplift-engine `/bid` |
| Kafka | `9093` | `9092` | Exposed for external producers |
| Kafka UI | `9000` | `8080` | Browse topics and messages |
| Redis | internal only | — | Not exposed on host |

---

## Makefile commands

```bash
make up       # docker-compose up -d (builds all service images)
make down     # docker-compose down (stops and removes containers)
make demo     # runs end-to-end demo without Docker
make test     # runs tests for all four service repos
make lint     # ruff check across all service repos
make labels   # generate LLM training labels for rankflow (requires ANTHROPIC_API_KEY)
make dataset  # replay eventsourced-ml events to build training.parquet
```

---

## Demo (no Docker required)

```bash
make demo
```

Runs three steps in sequence using the sibling repos:
1. Generates a synthetic PT/EN product catalog (`rankflow/data/generate_catalog.py`)
2. Runs the uplift policy comparison: random vs CTR vs X-Learner vs oracle
3. Shows the drift simulation: 1000 events with `--dry-run` (no Kafka needed)

---

## API gateway

### `POST /rank`

```json
{
  "user_id": "u_00042",
  "query": "tênis running masculino",
  "top_k": 20,
  "context": {}
}
```

Fans out in parallel to ranking-service (`/search`) and feature-service (`/features/{user_id}`). Returns:

```json
{
  "user_id": "u_00042",
  "results": [ {"item_id": "...", "score": 0.91, "title": "..."} ],
  "personalization_features": { "user_ctr_1h": 0.09, "category_ctr_1h": 0.12 },
  "latency": { "ranking_ms": 18.4, "feature_ms": 3.1 }
}
```

### `POST /bid`

```json
{
  "user_id": "u_00042",
  "category": "eletrônicos",
  "floor_price": 2.5,
  "user_segment": "young_adult",
  "device": "mobile"
}
```

Proxies to uplift-service, which returns an uplift score and recommended bid price.

### `GET /health`

Checks all three downstream services:

```json
{
  "gateway": "ok",
  "services": { "ranking": "ok", "features": "ok", "uplift": "ok" },
  "healthy": true
}
```

---

## Running tests

```bash
# Tests across all four service repos
make test

# Or per-service
pytest ../rankflow/tests -v
pytest ../driftguard/tests -v
pytest ../uplift-engine/tests -v
pytest ../eventsourced-ml/tests -v
```

---

## Design decisions

**Why separate service repos instead of a monorepo?**  
Each service is independently deployable and testable. `rankflow` can serve as a standalone ranker without `uplift-engine`. `driftguard` can feed features to any system. The sibling-repo pattern lets each project be used alone or together.

**Why asyncio.gather for the ranking + feature fanout?**  
Feature lookup from Redis and ranking are independent operations. Sequential calls would add ~15–20ms (feature service latency) to every ranking request for no reason. The gateway fans them out concurrently and merges results, staying within the 50ms budget.

**Why 2s timeout per service?**  
Tight enough to prevent cascading delays from a slow service; loose enough to accommodate cold starts and GC pauses. The gateway degrades gracefully: if the feature service times out, it returns `{}` for personalization features rather than failing the whole request.

**Why port remapping (9100–9103 instead of 8000–8003)?**  
To avoid conflicts with other projects in this workspace. All internal service-to-service communication uses the original ports (8001–8003) via Docker network hostnames.

---

## Roadmap

- [ ] **Trace ID propagation** — the gateway assigns `X-Trace-ID` headers but downstream services don't forward them to their own logs; wire through for full distributed tracing
- [ ] **Rate limiting** — add per-user and per-IP rate limits at the gateway level (currently unlimited)
- [ ] **Authentication** — the gateway has a placeholder comment for auth but no implementation; add JWT verification before forwarding to services
- [ ] **Kafka event pipeline** — wire the event pipeline from `eventsourced-ml` so that ranking interactions publish to Kafka for training data collection
- [ ] **Helm chart** — Kubernetes manifests for the full platform with HPA on the API gateway
- [ ] **Benchmark script** — end-to-end latency test measuring p50/p99 for `/rank` under concurrent load

## Relation to other projects

`personaflow` is the integration layer that assembles [`rankflow`](../rankflow), [`driftguard`](../driftguard), [`uplift-engine`](../uplift-engine), and [`eventsourced-ml`](../eventsourced-ml) into a production-ready platform. [`ml-platform`](../ml-platform) is the MLOps system that would manage the model lifecycle for the ranking and uplift models running here.
