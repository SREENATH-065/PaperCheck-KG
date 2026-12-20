# PaperCheck KG

**Verified Research Paper Knowledge Graph Platform**

An end-user research platform with a Claude-inspired editorial UI (`React + TypeScript + Vite + Tailwind + Cytoscape.js`) and a `FastAPI` backend powered by **Neo4j Aura Free** (with automatic local SQLite fallback) and **Groq (`openai/gpt-oss-120b`)**.

Users never need to enter API keys or database links — you configure those once on the server (`.env` or cloud host dashboard), and researchers simply open one URL to import PDFs, search arXiv live, inspect quoted evidence, resolve contradictions, and export verified tables.

---

## Key Features

- **3 Ways to Import Papers:** Drag-and-drop PDFs (PyMuPDF), **live arXiv search / URL import**, or a one-click **60-paper demo dataset** (`backend/data/papers.json`).
- **Ontology & Provenance:** 5 node types (`Paper`, `Author`, `Method`, `Dataset`, `Metric`), 6 edge types (`authored_by`, `uses_method`, `evaluates_on`, `reports_metric`, `cites`, `improves_on`), and mandatory quote/confidence/URL provenance on every edge.
- **Verification & Trust Layer:** Schema validation, smart entity deduplication (`"K. He"` → `"Kaiming He"`, `"graph-based RAG"` → `"GraphRAG"`), verbatim quote grounding, cross-paper contradiction detection, and a human-in-the-loop Verification Queue.
- **Human-First Query Lab:** Synthesized plain-English cited summary + results table + interactive subgraph, with the raw Cypher query tucked behind a collapsible toggle.
- **Preferences & Export:** Sensitivity presets (`Strict` / `Balanced` / `Exploratory`) and one-click downloads for `claims.csv`, `contradictions.csv`, and `graph.json`.

---

## Run Locally (Single URL)

Because FastAPI serves the built React app from `frontend/dist`, you only need **one command** after building the frontend:

```powershell
# 1. Build the frontend once
cd frontend
npm install
npm run build
cd ..

# 2. Configure server secrets once (copy .env.example -> .env)
#    Set NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE, GROQ_API_KEY

# 3. Start the full app on http://localhost:8000
.\venv\Scripts\Activate.ps1
cd backend
uvicorn app.main:app --port 8000
```

Open **`http://localhost:8000`** (API docs at `http://localhost:8000/docs`).

For frontend hot-reload during development, run `npm run dev` inside `frontend/` and open `http://localhost:5173`.

---

## Deploy to the Web (Recommended: Render / Railway with Docker)

Vercel is great for static frontends, **but this app includes a Python FastAPI backend (PyMuPDF + Neo4j driver + Groq)**. The cleanest free deployment is **one Docker service on Render or Railway** — it builds the React frontend and serves both UI and API from a single HTTPS URL:

### Option A — Render (Free, 1 Blueprint)
1. Push this repo to GitHub (`.env` is gitignored so your secrets stay safe).
2. In Render, click **New → Blueprint** and select the repo (uses [`render.yaml`](render.yaml) and [`Dockerfile`](Dockerfile)).
3. Fill in your environment variables in the Render dashboard:
   - `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`
   - `GROQ_API_KEY` (and `GROQ_MODEL=openai/gpt-oss-120b`)
4. Deploy — share the generated `https://papercheck-kg.onrender.com` link with anyone.

### Option B — Local Docker
```powershell
docker build -t papercheck-kg .
docker run -p 8000:8000 --env-file .env papercheck-kg
```

### Option C — Vercel Frontend + Render Backend (Split)
If you specifically want the UI on Vercel:
1. Deploy the backend on Render/Railway.
2. In Vercel, set Root Directory to `frontend` and add a rewrite in `frontend/vercel.json` pointing `/api/*` to your Render backend URL.

---

## Architecture

- `backend/app/schemas/ontology.py` — Pydantic v2 ontology & strict domain/range validation
- `backend/app/db/` — Neo4j Aura/Docker store (`schema.cypher`, batched `UNWIND MERGE`) + SQLite fallback
- `backend/app/services/arxiv_service.py` — Live arXiv Atom API search & URL import
- `backend/app/services/extractor.py` — Groq structured JSON extraction + offline heuristic fallback
- `backend/app/services/deduplicator.py` — Similarity clustering & alias merge log
- `backend/app/services/verifier.py` — Quote grounding, confidence gating & contradiction detection
- `backend/app/services/query_service.py` — 5 multi-hop presets, Groq NL-to-Cypher & plain-English answer synthesis
- `backend/app/api/export.py` — CSV & JSON download endpoints
- `frontend/src/pages/` — 5 Claude-inspired editorial screens (light + dark mode)
