# Riyou-Nexus — developer entry points.
# `make setup` then the pipeline verbs mirror the `exdeval` CLI.

.PHONY: setup check-python download extract distil verify generate test lint format

# Fail fast on an unsupported interpreter. Without this check, pip on Python 3.10 does
# not report the real problem — it backtracks through dozens of versions of the dev-extra
# packages hunting for a combination that satisfies requires-python, downloading well over
# 100 MB and taking several minutes before it gives up. Verified 2026-07-31 on a clean
# Python 3.10.12 machine. One line here turns that into an immediate, readable message.
check-python:
	@python3 -c 'import sys; \
	sys.exit(0) if sys.version_info[:2] >= (3, 11) else \
	(sys.stderr.write("\n  exdeval needs Python 3.11 or newer — found %d.%d\n" % sys.version_info[:2] + \
	"  Install 3.11+ (e.g. conda create -n exdeval python=3.11) and re-run make setup.\n\n"), sys.exit(1))'

setup: check-python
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
	@if [ "$(ALLOW_GENERATE)" != "1" ]; then \
		echo "REFUSING: paid generation requires explicit opt-in."; \
		echo "Run: make generate ALLOW_GENERATE=1"; \
		exit 2; \
	fi
	exdeval generate --setup 1 --allow-generate

test:
	pytest

lint:
	ruff check .
	black --check .

format:
	ruff check --fix .
	black .
