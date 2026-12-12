# Agent Studio | AI Agents Internship Portfolio

## Recruiter showcase (no API key required)

Open [showcase/index.html](showcase/index.html) in your browser after cloning or downloading this repository. No Python, Node, credentials or campus files are needed for this standalone offline demo.

- Campus assistant: fictional knowledge base, keyword retrieval, supporting source quotes and abstention examples.
- Customer feedback intelligence: fictional skincare reviews, sentiment and theme counts, editable support replies, human approval and CSV export.
- Evaluation: twelve authored retrieval checks and four sentiment checks, with expected/actual outcomes and measured browser processing time. These are synthetic regression checks, not real-world accuracy.

The offline showcase uses deterministic keyword and lexicon rules, **not** Gemini, embeddings or FAISS. The original RAG and four-agent portfolio implementations remain below. No data leaves the browser. The fictional campus policies are not KJSIT policies; product reviews are invented and are not Pilgrim customer data. The local sentiment baseline cannot reliably interpret sarcasm, context or complex negation.

### Two-minute walkthrough

1. Ask about library hours, expand the source, then ask for your individual CGPA and show abstention.
2. Load the skincare reviews, inspect recurring themes, edit and approve a reply, and export only approved drafts.
3. Run evaluation and explain the limits of authored test cases. For the actual RAG pipeline, follow the setup below with authorized local documents.

---

Four agent workspaces built by Mahi Khati: Campus Copilot, Review Intelligence, Research Brief, and Workflow Audit. The React dashboard and FastAPI backend reuse the original campus RAG pipeline. See [portfolio setup, demo and limitations](PORTFOLIO.md).

**Start all four on Windows:** `powershell -ExecutionPolicy Bypass -File .\start-portfolio.ps1` (existing venv and Node.js LTS required). Open http://127.0.0.1:8000.

---

## Original CampusCopilot implementation

An unofficial multilingual campus information assistant for K. J. Somaiya Institute of Technology (KJSIT). It uses retrieval-augmented generation (RAG) to help students find institutional information without inventing policies.

## Architecture

```mermaid
flowchart LR
 A[Official webpages and authorized PDFs] --> B[Extract and chunk]
 B --> C[Multilingual E5 embeddings]
 C --> D[FAISS index]
 Q[Student question] --> E[Semantic retrieval]
 D --> E
 E --> F[Local evidence view]
 E --> G[Optional Gemini generation]
 G --> H[Source and quote validation]
 H --> I[Streamlit chatbot]
 F --> I
```

## Dataset and methods

The initial local preparation run reported 7 website documents, 6 PDFs, 90 non-empty PDF pages and 238 chunks. Each chunk contains 120 words at most, with 25 words of overlap and source metadata. The E5-small model generates normalized 384-dimensional vectors; FAISS inner-product search ranks them by cosine similarity. The retrieval threshold is experimental, not a probability of correctness.

## Setup (Windows PowerShell)

Python 3.12 is recommended for the original environment.

```powershell
git clone https://github.com/m4hiikhati/CampusCopilot-AI.git
cd CampusCopilot-AI
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Data and generated storage are deliberately excluded from Git. Run the scraper only against permitted public pages and place authorized policy PDFs in `data/pdfs/`. Automated PDF downloads may fail with HTTP 403; obtain the documents through legitimate college channels rather than bypassing restrictions.

```powershell
python src/web_scraper.py
python src/prepare_data.py
python src/retrieval.py build
python -m streamlit run app.py
```

If data is already prepared, skip scraping and preparation. The first embedding run downloads a pretrained model.

## Optional Gemini mode

Quick AI answers is the default mode, with references collapsed below each answer. Local document search is available separately and does not require an API key. To enable answer generation, copy `.env.example` to `.env`, set `GEMINI_API_KEY` and a supported `GEMINI_MODEL`. Never commit the key. Only use Gemini mode if you are authorized to send relevant institutional excerpts and questions to Google's API. API usage may incur charges.

## Testing and evaluation

```powershell
python -m unittest discover -s tests -v
python src/retrieval.py smoke-test
python -m src.evaluate
```

Optional authorized live generation evaluation (up to 25 API requests):

```powershell
python -m src.evaluate --gemini --authorized
```

The report is written locally to `storage/evaluation.csv`. It includes 20 campus questions and five expected-abstention cases. Source-name Hit@5 and MRR measure a coarse retrieval proxy; a relevant title does not establish that the exact answer is present. Review source evidence and manually score correctness and groundedness. No evaluation results or accuracy figures are claimed until executed and reviewed.

## Safeguards and limitations

- External generation is the default interface mode but is blocked until explicit consent and an API key are present; local search remains available.
- Source identifiers and supporting verbatim quotes are checked against retrieved text.
- Citation validation does not prove that generated claims logically follow from the quotes.
- Historical policies and incomplete or conflicting documents require human verification.
- PDF links may lead to the official handbook listing rather than the individual document.
- The assistant cannot access student-specific records, verify current schedules absent from its corpus, or provide official decisions.
- The current application processes standalone questions, not conversational follow-ups. Repeated identical successful AI questions are cached within a chat session; response times are measured in the interface. Gemini 3 Flash text models use low thinking effort when supported.

This is an educational prototype, not an official institutional service.
