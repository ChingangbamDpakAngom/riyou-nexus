# Riyou-Nexus — developer entry points.
# `make setup` then the pipeline verbs mirror the `exdeval` CLI.

.PHONY: setup download extract distil verify generate test lint format

setup:
	pip install -e ".[dev]"

download:
	exdeval download

extract:
	exdeval extract

distil:
	exdeval distil --setup 1

verify:
	exdeval verify --setup 1

generate:
	exdeval generate --setup 1

test:
	pytest

lint:
	ruff check .
	black --check .

format:
	ruff check --fix .
	black .
