.PHONY: semantic-model check-hosted setup run check check-backend check-frontend smoke build demo storefront pilot pilot-bundle diagnosis blend-regression
setup:
	uv sync --locked --python 3.14
	$(MAKE) semantic-model
	cd frontend && npm ci --ignore-scripts --no-fund --no-audit
	$(MAKE) build

semantic-model:
	.venv/bin/python -m scripts.setup_minilm

build:
	cd frontend && npm run build

run:
	.venv/bin/python -m gtm_lab serve --personal

demo:
	.venv/bin/python -m gtm_lab --db .local/demo.sqlite serve --port 8774

pilot:
	.venv/bin/python -m gtm_lab pilot

pilot-bundle:
	.venv/bin/python scripts/package_pilot.py

storefront:
	.venv/bin/python -m evaluations.storefront

diagnosis:
	.venv/bin/python -m evaluations.diagnosis

blend-regression:
	.venv/bin/python -m evaluations.blend_regression

check: check-backend check-frontend

check-backend:
	.venv/bin/ruff check gtm_lab tests evaluations scripts
	.venv/bin/ruff format --check gtm_lab tests evaluations scripts
	.venv/bin/pytest -q

check-frontend:
	cd frontend && ./node_modules/.bin/prettier --check index.html EvaluationHub.tsx Investigation.tsx Onboarding.tsx ModelChooser.tsx src.tsx campaign.ts workspace.ts plugins style.css landing.mjs landing.test.mjs lead.test.mjs hosted.test.mjs storefront.mjs decision.test.mjs variant-probe.mjs variant-probe.test.mjs diagnosis.mjs blend-regression.mjs blend-policy.mjs blend-policy.d.mts
	$(MAKE) build
	cd frontend && node --test variant-probe.test.mjs landing.test.mjs decision.test.mjs lead.test.mjs

smoke:
	.venv/bin/ruff check tests/smoke_workspace.py
	.venv/bin/ruff format --check tests/smoke_workspace.py
	.venv/bin/pytest -q tests/smoke_workspace.py

check-hosted:
	@test -n "$$GTM_TEST_DATABASE_URL" || { echo "Set a local GTM_TEST_DATABASE_URL ending in _test"; exit 1; }
	.venv/bin/pytest -q tests/test_hosted.py tests/smoke_hosted.py
