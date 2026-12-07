# Agent Studio — Mahi Khati

Four independent agent workspaces with a shared React interface and FastAPI backend. Original CampusCopilot Streamlit application remains available.

| Workspace | Implementation | Demo input |
|---|---|---|
| Campus Copilot | Multilingual E5 + FAISS; local extractive baseline or authorized Gemini; expandable citations | Library timings, attendance, placements |
| Review Intelligence | Local lexicon sentiment, themes, complaint/praise counts, editable drafts, SQLite approval gate | Built-in hospitality sample |
| Research Brief | Live DDGS search or manually supplied source excerpts; linked findings and dates when provided | Electric vehicle adoption in India |
| Workflow Audit | CSV/XLSX parsing, missing/duplicate/invalid numeric/maximum/IQR checks, status note and safe CSV export | Built-in expense sample |

## Run on Windows

From the existing project root with its Python 3.12 virtual environment and local index:

```powershell
git pull origin main
powershell -ExecutionPolicy Bypass -File .\start-portfolio.ps1
```

Install Node.js LTS first if npm is missing. Open http://127.0.0.1:8000. First launch installs extra dependencies and builds the React frontend. Subsequent launches can use `python -m uvicorn portfolio.server:app --host 127.0.0.1 --port 8000` directly. If the campus index is absent, run `python src/retrieval.py build` after authorized data preparation. Keep .env local.

## Evaluation

```powershell
python -m unittest discover -s tests -v
python -m src.evaluate
```

These are test instructions, not claimed results. The portfolio tests use synthetic data; real retrieval correctness requires reviewing local sources. Live research snippets are not independently verified. Review classification is an English lexical baseline, not an LLM or trained sentiment model. Local campus extraction may abstain or select incomplete passages; use authorized Gemini mode for smoother responses. The four workspaces share one server, not four independent deployments. No authentication is provided; run on localhost only. No automatic external publishing takes place.

## Demo sequence

1. Campus: show an answer and collapsed evidence; ask a question outside the corpus.
2. Reviews: load sample, examine sentiment/themes, edit one reply, approve and export only approved responses.
3. Research: enter a market question, inspect source links and disclosure, download the brief.
4. Workflow: load sample, select id and amount, set a maximum of 1000, audit and export exceptions.

This is an educational portfolio and not an official campus or business service.
