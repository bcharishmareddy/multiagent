# AI-Powered Scientific Research Automation & Multi-Agent Collaboration Platform (SciAgent)

A full-stack, student-friendly multi-agent research assistant built with free tools. Enter a research topic (plus optional starter PDFs) and a team of AI agents searches real scholarly APIs, builds a local RAG knowledge base, extracts findings, proposes research gaps and hypotheses, pauses for your approval, designs a methodology, drafts a cited report, fact-checks every claim, and exports to Markdown, DOCX, PDF, and BibTeX.

---

## Architecture Diagram

```mermaid
flowchart TD
    UI["React + Vite + Tailwind v4\n(Home, Live Timeline, 5 Workspace Tabs)"] -->|REST / PDF Upload| API["FastAPI Backend"]
    API -->|SSE Event Stream| UI
    API --> Graph["LangGraph Orchestrator\n(AsyncSqliteSaver Checkpointer)"]

    Graph --> Lit["Literature Agent\n(3-5 queries, 4 APIs, dedupe, rank)"]
    Lit --> KB["Knowledge Base / RAG\n(PyMuPDF + MiniLM + ChromaDB)"]
    KB --> Ana["Analysis & Hypothesis Agent\n(findings, 2-3 gaps, hypotheses)"]
    Ana --> CP{"Human Checkpoint\n(interrupt: pick/edit gaps)"}
    CP -->|"Command(resume=...)"| Meth["Methodology Agent\n(plan + pure-Python metric table)"]
    Meth --> Wri["Writer Agent\n(sections + code-built References)"]
    Wri --> Cri["Critic Agent\n(code check + LLM claim check)"]

    Cri -->|"wording issue & loops < 2"| Wri
    Cri -->|"missing evidence & loops < 2"| LitRef["Targeted Literature Refresh\n+ KB Ingest"]
    LitRef --> Wri
    Cri -->|"pass OR loops == 2\n(flag remaining unsupported)"| Out["Final Workspace\n+ MD / DOCX / PDF / BibTeX"]
```

---

## Tech Stack (Free Tools)

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11+ (tested on 3.13.5), FastAPI, Pydantic v2, Uvicorn |
| Orchestration | LangGraph + `langgraph-checkpoint-sqlite` (`AsyncSqliteSaver`) |
| LLM | Gemini API (`google-genai` SDK) — isolated in one file: `backend/app/tools/llm_client.py` |
| Embeddings | Local `sentence-transformers` (`all-MiniLM-L6-v2` on CPU) with SQLite cache |
| Vector DB | ChromaDB (local, persistent, strictly filtered by `project_id`) |
| App DB | SQLite (WAL mode: `projects`, `papers`, `events`, `api_cache`, `embedding_cache`) |
| PDF Parsing | PyMuPDF (`pymupdf`) |
| Paper Sources | arXiv, OpenAlex, PubMed (E-utilities), Semantic Scholar |
| Frontend | React + Vite + TypeScript + Tailwind CSS v4 |
| Live Progress | Server-Sent Events (`sse-starlette`) |
| Exports | Markdown (`.md`), DOCX (`python-docx`), PDF (`reportlab`), BibTeX (`.bib`) |

---

## Project Structure

```text
multiagent/
├── .env.example
├── README.md
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── api/       # health, projects, stream (SSE), workspace, export, events
│   │   ├── agents/    # literature, knowledge_base, analysis, methodology, writer, critic
│   │   ├── prompts/   # separate .txt prompt files per agent
│   │   ├── graph/     # workflow.py (LangGraph orchestrator)
│   │   ├── rag/       # chunker, embedder, vector_store, service
│   │   ├── tools/     # llm_client, http_client, 4 paper APIs, dedup, pdf_parser, metrics_table
│   │   ├── models/    # state.py (shared ResearchState), api_schemas.py
│   │   └── export/    # markdown, docx, pdf, bibtex exporters
│   └── tests/         # unit tests + live E2E acceptance script
└── frontend/
    └── src/
        ├── api/       # typed REST + SSE helpers
        ├── pages/     # HomePage, ProjectPage
        └── components/# AgentTimeline, PapersTab, GapsTab, MethodologyTab, DraftEditorTab, FactCheckTab, CitationDrawer, PdfUploader, ExportBar, ThemeToggle
```

---

## Setup Instructions (Windows PowerShell)

### 1. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your **real** Gemini API key (never commit `.env` or paste secrets into `.env.example`):

```powershell
Copy-Item .env.example .env
```

Key settings in `.env`:
- `GEMINI_API_KEY`: required for agent runs (free tier from Google AI Studio).
- `LLM_MODEL`: defaults to `gemini-3.8-flash` in `.env.example`. *(Tip: if `gemini-3.8-flash` times out on your free tier, `gemini-3.5-flash-lite` responds in ~1–2s.)*
- Optional free keys for higher paper API quotas: `SEMANTIC_SCHOLAR_API_KEY`, `OPENALEX_API_KEY`, `OPENALEX_MAILTO`, `NCBI_API_KEY`, `NCBI_EMAIL`.

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 3. Frontend Setup
```powershell
cd frontend
npm install
```

---

## Running the Application

Open two terminals:

**Terminal 1 — Backend (http://127.0.0.1:8000):**
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (http://127.0.0.1:5173):**
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173` in your browser.

---

## Running Tests

**Fast automated test suite:**
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

**Live end-to-end acceptance test (real APIs + real MiniLM + real Gemini + 4 exports):**
```powershell
cd backend
.\.venv\Scripts\python.exe tests/test_e2e_plant_disease.py
```

---

## Demo Script (5 Minutes)

1. Open `http://127.0.0.1:5173` and toggle Dark/Light mode to show responsive styling.
2. Click **"Use demo topic: Plant disease leaf detection"** (fills *"Using deep learning to detect plant diseases from leaf images"*). Optionally drop a starter PDF (validated: `.pdf` only, ≤ 20 MB).
3. Click **Start Research Run**. Watch the live **Agent Timeline** and expandable logs stream progress via SSE as `Literature` → `Knowledge Base` → `Analysis` run.
4. Notice the **Human Checkpoint** pause in `Gaps & Hypotheses`. Check/uncheck or edit a gap title, then click **Continue to Methodology →**.
5. Watch `Methodology` → `Writer` → `Critic` (and up to 2 bounded revision loops if needed) complete.
6. Walk through all 5 workspace tabs:
   - **Papers**: real DOIs, external source links, open-access badges, and stored chunk counts.
   - **Methodology**: datasets/models/baselines + pure-Python comparison table showing `"not reported"` for missing values.
   - **Draft Editor**: click any inline `[P1]` citation pill to open the **Citation Drawer** showing exact text chunks and page numbers; edit text in *Edit Markdown* mode to show debounced autosave.
   - **Fact-Check**: show `Supported`, `Partly Supported`, `Unsupported` badges, code-check provenance verification, and visible warning flags for any unresolved claims.
7. Click **Markdown (.md)**, **DOCX**, **PDF**, and **BibTeX (.bib)** to download all four deliverables.

---

## Reliability & Security Notes

- **Zero hallucinated citations/references:** References and BibTeX are generated solely by deterministic Python code from stored API/upload metadata. Critic verifies every `[Pn]` ID, DOI, and URL against stored records.
- **No LLM code execution:** Comparison tables are built by ordinary Python (`app/tools/metrics_table.py`).
- **Prompt-injection protection:** Retrieved paper chunks are wrapped in `<paper_data>` delimiters (with closing tags escaped) and all prompts instruct models never to follow instructions found inside papers.
- **Upload security:** Validates `.pdf` extension, `%PDF-` magic header bytes, strict 20 MB limit, UUID filenames, and path-traversal guards.
- **Rate-limit resilience:** Per-source request throttling (including arXiv's 1 req / 3s rule), exponential backoff on HTTP 429/5xx, SQLite caching for API calls and embeddings, and partial-source failure tolerance.
- **Never fabricates papers:** If fewer than 10 real papers are found, the app displays an explicit warning.

## Out of Scope for Version 1

User authentication/login, real-time multi-user editing, payments, and cloud deployment.
