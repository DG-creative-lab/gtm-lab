.PHONY: setup run check check-backend check-frontend smoke build demo storefront
setup:
	uv sync --locked --python 3.14
	cd frontend && npm ci --ignore-scripts --no-fund --no-audit
	$(MAKE) build

build:
	cd frontend && npm run build

run:
	.venv/bin/python -m gtm_lab serve --personal

demo:
	.venv/bin/python -m gtm_lab --db .local/demo.sqlite serve --port 8774

storefront:
	.venv/bin/python -m evaluations.storefront

check: check-backend check-frontend

check-backend:
	.venv/bin/ruff check gtm_lab tests evaluations
	.venv/bin/ruff format --check gtm_lab tests evaluations
	.venv/bin/pytest -q

check-frontend:
	cd frontend && ./node_modules/.bin/prettier --check index.html EvaluationHub.tsx Investigation.tsx Onboarding.tsx src.tsx campaign.ts workspace.ts plugins style.css landing.mjs landing.test.mjs lead.test.mjs storefront.mjs decision.test.mjs
	$(MAKE) build
	cd frontend && node --test landing.test.mjs decision.test.mjs lead.test.mjs

smoke:
	.venv/bin/ruff check tests/smoke_workspace.py
	.venv/bin/ruff format --check tests/smoke_workspace.py
	.venv/bin/pytest -q tests/smoke_workspace.py
