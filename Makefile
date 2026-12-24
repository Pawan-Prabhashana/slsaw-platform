.PHONY: help setup test lint lite up down integration train

help:  ## Show this list
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/:/' | column -t -s ':'

setup:  ## Install Python and web dependencies
	uv sync --extra dev --extra train
	npm --prefix web ci

test:  ## Unit tests, Python and web
	uv run pytest
	npm --prefix web test

lint:  ## Linters and type checks
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	npm --prefix web run lint

lite:  ## Everything in one process, no Docker
	npm --prefix web run build
	uv run slsaw lite

up:  ## Full stack with Kafka and Elasticsearch
	docker compose up --build --detach --wait

down:  ## Stop the full stack, keep its data
	docker compose down

integration:  ## Tests that need the full stack running
	uv run pytest -m integration

train:  ## Rebuild data and retrain every model
	uv run python -m training.build_reference
	uv run python -m training.flood_train
	uv run python -m training.news_train
	uv run python -m training.figures
