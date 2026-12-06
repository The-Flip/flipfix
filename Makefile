# Tool paths — auto-detect .venv if present, fall back to system tools.
# Override individually with e.g. make test PYTHON=python3
PYTHON    ?= $(shell test -x .venv/bin/python && echo .venv/bin/python || echo python3)
RUFF      ?= $(shell test -x .venv/bin/ruff && echo .venv/bin/ruff || echo ruff)
MYPY      ?= $(shell test -x .venv/bin/mypy && echo .venv/bin/mypy || echo python3 -m mypy)
DJLINT    ?= $(shell test -x .venv/bin/djlint && echo .venv/bin/djlint || echo djlint)
PRECOMMIT ?= $(shell test -x .venv/bin/pre-commit && echo .venv/bin/pre-commit || echo pre-commit)

# Dev server port: 3547 spells FLIP on a phone keypad. Not Django's default 8000,
# so another project's dev server can't silently answer for Flipfix. Override with
# e.g. make runserver DEV_PORT=8001. Exported so scripts (sync-prod) can report it.
DEV_PORT  ?= 3547
export DEV_PORT

.PHONY: help
help:
	@echo "Django project Makefile commands:"
	@echo ""
	@echo "Setup:"
	@echo "  make bootstrap      - Install everything needed for development"
	@echo ""
	@echo "Development:"
	@echo "  make runserver      - Start development web server (port $(DEV_PORT))"
	@echo "  make runq           - Start development queue worker"
	@echo "  make runbot         - Start Discord bot"
	@echo "  make shell          - Start Django shell"
	@echo ""
	@echo "Testing:"
	@echo "  make test           - Run fast suite (excludes integration)"
	@echo "  make test-all       - Run full test suite (includes integration)"
	@echo "  make test-module M= - Run a single test module/class/method"
	@echo "                        e.g. make test-module M=flipfix.apps.catalog.tests.test_machine_list"
	@echo "  make test-models    - Run model tests only"
	@echo "  make test-js        - Run JavaScript tests (requires npm install)"
	@echo "  make eval-discord-bot-llm - Evaluate Discord bot LLM prompt"
	@echo ""
	@echo "Code Quality:"
	@echo "  make lint           - Format and lint code (auto-fixes issues)"
	@echo "  make typecheck      - Check Python types"
	@echo "  make quality        - Lint and typecheck"
	@echo "  make precommit      - Run pre-commit hooks"
	@echo ""
	@echo "Database:"
	@echo "  make migrate        - Run database migrations"
	@echo "  make migrations     - Create new migrations"
	@echo "  make superuser      - Create superuser"
	@echo "  make sample-data    - Create sample data (dev only)"
	@echo "  make pull-sample-machines - Refresh machines.json fixture from prod API (needs SAMPLE_DATA_API_KEY)"
	@echo "  make db-up          - Start the local Postgres container (docker compose)"
	@echo "  make db-down        - Stop the local Postgres container (keeps data)"
	@echo "  make db-reset       - Stop the local Postgres container and DELETE its data"
	@echo "  make sync-prod      - Refresh local DB with sanitized production data (needs PROD_DATABASE_URL)"
	@echo ""
	@echo "Documentation:"
	@echo "  make agent-docs     - Regenerate CLAUDE.md and AGENTS.md from source"
	@echo ""

.PHONY: bootstrap
bootstrap:
	scripts/bootstrap.sh

.PHONY: test
test:
	DJANGO_SETTINGS_MODULE=flipfix.settings.test $(PYTHON) manage.py test --keepdb --exclude-tag=integration

.PHONY: test-all
test-all:
	DJANGO_SETTINGS_MODULE=flipfix.settings.test $(PYTHON) manage.py test --keepdb

.PHONY: test-module
test-module:
ifndef M
	$(error Usage: make test-module M=flipfix.apps.catalog.tests.test_machine_list)
endif
	DJANGO_SETTINGS_MODULE=flipfix.settings.test $(PYTHON) manage.py test --keepdb $(M)

.PHONY: test-models
test-models:
	DJANGO_SETTINGS_MODULE=flipfix.settings.test $(PYTHON) manage.py test --keepdb --tag=models

.PHONY: test-js
test-js:
	npm test

.PHONY: eval-discord-bot-llm
eval-discord-bot-llm:
	$(PYTHON) manage.py eval_llm_prompt

.PHONY: runserver
runserver:
	@# Restart a stale server on this port. [r] stops the pattern matching this
	@# recipe's own shell, which would otherwise kill make itself.
	@pkill -f "manage.py [r]unserver $(DEV_PORT)" 2>/dev/null || true
	$(PYTHON) manage.py runserver $(DEV_PORT)

.PHONY: migrate
migrate:
	$(PYTHON) manage.py migrate

.PHONY: migrations
migrations:
	$(PYTHON) manage.py makemigrations

.PHONY: shell
shell:
	$(PYTHON) manage.py shell

.PHONY: superuser
superuser:
	$(PYTHON) manage.py createsuperuser

.PHONY: runq
runq:
	@pkill -f "manage.py qcluster" 2>/dev/null || true
	$(PYTHON) manage.py qcluster

.PHONY: runbot
runbot:
	@pkill -f "manage.py run_discord_bot" 2>/dev/null || true
	$(PYTHON) manage.py run_discord_bot

.PHONY: sample-data
sample-data:
	$(PYTHON) manage.py create_sample_data

.PHONY: pull-sample-machines
pull-sample-machines:
	$(PYTHON) manage.py pull_sample_machines

.PHONY: db-up
db-up:
	docker compose up -d --wait db

.PHONY: db-down
db-down:
	docker compose down

.PHONY: db-reset
db-reset:
	docker compose down -v

.PHONY: sync-prod
sync-prod:
	scripts/sync_prod.sh

.PHONY: lint
lint:
	$(RUFF) format .
	$(RUFF) check . --fix
	$(DJLINT) templates/ --reformat --quiet

.PHONY: typecheck
typecheck:
	$(MYPY) flipfix

.PHONY: quality
quality: lint typecheck
	@echo "All quality checks passed!"

.PHONY: precommit
precommit:
	@echo "Running pre-commit checks..."
	$(PRECOMMIT) run --all-files

.PHONY: agent-docs
agent-docs:
	python3 scripts/build_agent_docs.py
