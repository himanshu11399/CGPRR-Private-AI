# Convenience wrappers. Everything also runs without make: `uv run cgprr-demo`.
.PHONY: demo test typecheck eval eval-llm match data calc web ui ui-dev

demo:        ## tests + Q&A samples + 40-question evaluation + Hirrx report
	uv run cgprr-demo

test:
	uv run pytest -q

typecheck:
	uv run mypy

eval:
	uv run cgprr-eval --gate

eval-llm:    ## local Qwen2.5-1.5B (~3 GB download once, ~15 min on CPU)
	uv run cgprr-eval --llm --no-ablation

match:
	uv run cgprr-match

data:        ## regenerate the synthetic Hirrx resumes/jobs (deterministic)
	uv run python -m cgprr_ai.hirrx_data

calc:        ## rebuild analysis/CGPRR_calculations.xlsx and verify every formula independently
	uv run --with openpyxl python analysis/build_calculations.py
	uv run --with "openpyxl==3.0.10" --with pycel python analysis/verify_calculations.py

web:         ## local web UI on http://127.0.0.1:8000 (uses the committed React build; no Node needed)
	uv run cgprr-web

ui:          ## rebuild the React UI into src/cgprr_ai/static (needs Node 20+)
	cd frontend && npm ci && npm run build

ui-dev:      ## React dev server with hot reload on :5173, proxying /api to `make web`
	cd frontend && npm run dev
