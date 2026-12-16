.PHONY: setup run check build demo
setup:
	uv sync --locked --python 3.14
	cd frontend && npm ci --ignore-scripts --no-fund --no-audit
	$(MAKE) build

build:
	cd frontend && npm run build

run:
	.venv/bin/python -m agent_workspace serve --personal

demo:
	.venv/bin/python -m agent_workspace --db .local/demo.sqlite serve --port 8774

check:
	.venv/bin/ruff check agent_workspace tests evaluations
	.venv/bin/ruff format --check agent_workspace tests evaluations
	.venv/bin/pytest -q
	cd frontend && ./node_modules/.bin/prettier --check index.html EvaluationHub.tsx Investigation.tsx Onboarding.tsx src.tsx campaign.ts workspace.ts plugins style.css
	$(MAKE) build
