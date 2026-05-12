.PHONY: up down demo test lint

## Start the full platform
up:
	docker-compose -f infra/docker-compose.yml up -d
	@echo "personaflow running:"
	@echo "  API Gateway:  http://localhost:8000"
	@echo "  Kafka UI:     http://localhost:9000"
	@echo "  Redis Insight: http://localhost:5540"

## Stop all services
down:
	docker-compose -f infra/docker-compose.yml down

## Run end-to-end demo (no Docker required)
demo:
	@echo "=== 1. Generating synthetic catalog ==="
	cd ../rankflow && python data/generate_catalog.py
	@echo "=== 2. Running uplift demo ==="
	cd ../uplift-engine && python scripts/demo.py
	@echo "=== 3. Showing drift simulation ==="
	cd ../driftguard && python -m driftguard.producer.event_generator --dry-run --n-events 1000

## Run all tests
test:
	pytest ../rankflow/tests ../driftguard/tests ../eventsourced-ml/tests ../uplift-engine/tests -v

## Lint all services
lint:
	ruff check ../rankflow/src ../driftguard/src ../eventsourced-ml/src ../uplift-engine/src

## Generate training labels (requires ANTHROPIC_API_KEY)
labels:
	cd ../rankflow && python scripts/generate_labels.py

## Build training dataset from event replay
dataset:
	cd ../eventsourced-ml && python scripts/build_training_dataset.py \
		--start 2024-01-01 --end 2024-06-01 \
		--output data/training.parquet
