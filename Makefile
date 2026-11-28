PYTHON := .venv/bin/python
PYTEST := .venv/bin/pytest
RUFF := .venv/bin/ruff

.PHONY: install lint test eval api ui mcp

install:
	.venv/bin/pip install -e ".[dev]"

lint:
	$(RUFF) check src tests evals

test:
	$(PYTEST) -v

eval:
	$(PYTHON) evals/run_evals.py

api:
	.venv/bin/uvicorn finops_agent.api:app --reload --port 8000

ui:
	.venv/bin/streamlit run src/finops_agent/ui.py

mcp:
	$(PYTHON) -m finops_agent.mcp_server
