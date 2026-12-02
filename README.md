# CareerIQ — AI Document Intelligence Platform

CareerIQ is a single-page **AI Document Intelligence** application powered by Retrieval-Augmented Generation (RAG).

**Core Workflow:**
`Upload Document -> Validate & Extract -> Chunk & Embed -> Store in ChromaDB + SQLite -> Ask Questions or Run AI Actions -> Grounded Answers with Citations`

---

## Key Features

- **Single-Page Document Workspace (`frontend/`):**
  - Drag-and-drop and file-browser upload for **PDF**, **DOCX**, and **TXT** files (up to 10 MB) with upload progress and processing status.
  - Document library showing title, file type, status (`Ready`, `PENDING_DELETION`, `DELETION_FAILED`), extracted chunk count, upload timestamp, active-context selector, and Delete / Retry Delete controls.
  - Built-in **AI Document Actions**: **Summarize**, **Ask Questions**, **Explain Concepts**, **Important Points**, **Study Notes**, **Practice Questions**, and **Key Info** — all powered by the same RAG retrieval and Gemini generation pipeline.
  - Conversational chat with message history, follow-up context, insufficient-context detection, and inline **Source Reference** cards (document name, page number, section name, chunk index, similarity score, and text snippet).
  - Live backend & SQLite WAL telemetry indicator in the header.

- **Streaming Upload Validation & Security (`backend/app/core/security.py`):**
  - Processes uploads in 64 KB bounded chunks without buffering full files in memory.
  - Enforces the configured 10 MB (`10,485,760` bytes) limit during streaming and computes SHA-256 incrementally.
  - Validates file signatures beyond extensions: `%PDF-` + `pymupdf` structure verification for PDF, ZIP + OOXML (`[Content_Types].xml`, `word/document.xml`) + CRC integrity check for DOCX, and strict incremental UTF-8 + null/binary control-byte checks for TXT.
  - Blocks path-traversal filenames and stores files using generated UUID filenames.

- **RAG Pipeline (`backend/app/services/rag/`):**
  - **Extraction:** `pymupdf` (1-indexed page numbers), `python-docx` (reading-order paragraphs/tables with heading sections), and UTF-8 `.txt` handling.
  - **Chunking:** `RecursiveCharacterTextSplitter` configured via environment variables (`700` characters, `150` overlap) preserving `document_id`, `user_id`, `page_number`, `section_name`, and `chunk_index`.
  - **Embeddings:** Lazy, thread-safe `SentenceTransformer` (`sentence-transformers/all-MiniLM-L6-v2`) running locally on CPU.
  - **Vector Store:** Persistent `ChromaDB` enforcing strict `user_id` isolation on upsert, similarity search, and deletion.
  - **Grounded LLM Generation:** Official `google-genai` SDK (`gemini-3.8-flash` default with `thinking_level=LOW` and automatic fallback to `gemini-3.1-flash-lite` on transient `503`/`429` errors), citing sources inline as `[Source N]`.

- **Database & Lifecycle Reliability:**
  - Synchronous SQLAlchemy 2.0 + SQLite with `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA busy_timeout=5000`, and `PRAGMA foreign_keys=ON`.
  - Alembic-managed schema migrations (`backend/alembic/`).
  - Per-user SHA-256 duplicate detection (`409 Conflict`) and retryable deletion (`PENDING_DELETION` / `DELETION_FAILED`) across ChromaDB, local disk, and SQLite.

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI `0.115.0`, Uvicorn, SQLAlchemy `2.0.35`, Alembic `1.13.3`, Pydantic v2
- **Document Processing:** PyMuPDF (`pymupdf`), `python-docx`, `puremagic`
- **RAG & AI:** `langchain-text-splitters`, `sentence-transformers` (`all-MiniLM-L6-v2`, CPU PyTorch), `chromadb`, `google-genai`
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Axios, `lucide-react`

---

## Project Structure

```text
CareerIQ/
├── .env.example
├── .python-version
├── render.yaml                   # Render single-service Blueprint
├── backend/
│   ├── alembic/                  # Alembic migration environment and versions
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py               # FastAPI app, lifespan checks, CORS, exception handlers
│   │   ├── api/
│   │   │   ├── deps.py           # get_db and get_current_user dependencies
│   │   │   ├── router.py         # /api/v1 router registration
│   │   │   └── v1/
│   │   │       ├── health.py     # Health & SQLite WAL telemetry endpoint
│   │   │       └── rag.py        # Document upload, management, deletion, query endpoints
│   │   ├── core/
│   │   │   ├── config.py         # Pydantic Settings, validators, OS-safe path resolution
│   │   │   ├── exceptions.py     # Domain exceptions
│   │   │   ├── logging.py        # Structured logging setup
│   │   │   └── security.py       # Streaming file validation & SHA-256 hashing
│   │   ├── db/
│   │   │   ├── base.py           # DeclarativeBase and UTC timestamp helper
│   │   │   └── session.py        # Synchronous SQLAlchemy engine & WAL pragmas
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   └── services/rag/         # Extractors, chunker, CPU embedder, Chroma store, Gemini LLM, orchestrator
│   └── tests/                    # Backend unit and integration test suites
├── frontend/
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── App.tsx
│       ├── components/layout/    # AppLayout and Header (health telemetry)
│       ├── pages/
│       │   └── DocumentIntelligencePage.tsx
│       ├── services/api.ts       # Typed Axios API client
│       └── types/index.ts
└── scripts/
    ├── render-build.sh           # Render Linux build script (Python + Vite)
    ├── render-start.sh           # Render startup script (Alembic + Uvicorn)
    ├── start-backend.bat
    └── start-frontend.bat
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Backend, SQLite WAL, and configured model status |
| `POST` | `/api/v1/rag/documents/upload` | Stream, validate, extract, chunk, embed, and index PDF/DOCX/TXT |
| `GET` | `/api/v1/rag/documents` | List current user's documents |
| `GET` | `/api/v1/rag/documents/{document_id}` | Get document metadata (ownership enforced) |
| `GET` | `/api/v1/rag/documents/{document_id}/chunks` | List ordered document chunks and provenance metadata |
| `DELETE` | `/api/v1/rag/documents/{document_id}` | Delete vectors, file, and DB records (`DELETION_FAILED` on partial failure) |
| `POST` | `/api/v1/rag/documents/{document_id}/retry-delete` | Retry cleanup for failed/pending deletions |
| `POST` | `/api/v1/rag/query` | Semantic retrieval + Gemini grounded generation (`qa` or action prompts) |

---

## Local Setup & Running

### 1. Backend Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Create `.env` from `.env.example` and configure your Gemini API key:

```powershell
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY=<your_api_key>
```

Apply database migrations from the `backend/` directory:

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
cd ..
```

Start the FastAPI backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173/` in your browser (API docs available at `http://127.0.0.1:8000/docs`).

---

## Testing & Build Verification

Run the backend test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/ -v
```

Run the frontend TypeScript check and production build:

```powershell
npm --prefix frontend run build
```

---

## Deploying to Render

CareerIQ ships ready for **single-service Render deployment** via [`render.yaml`](render.yaml) (FastAPI serves both `/api/v1/*` and the built Vite frontend when `CAREERIQ_SERVE_FRONTEND=True`):

1. **Blueprint Deploy (Recommended):**
   - In Render Dashboard, select **New + -> Blueprint** and connect `https://github.com/kushwahaayush1901/CareerIQ`.
   - Render automatically detects `render.yaml`, `.python-version` (`3.12.5`), `scripts/render-build.sh`, and `scripts/render-start.sh`.
   - Enter `GEMINI_API_KEY` when prompted (`SECRET_KEY` is auto-generated).
2. **Manual Web Service Deploy:**
   - **Runtime:** Python (`3.12.5`)
   - **Build Command:** `bash scripts/render-build.sh`
   - **Start Command:** `bash scripts/render-start.sh`
   - **Health Check Path:** `/api/v1/health`
   - **Required Environment Variables:** `GEMINI_API_KEY`, `SECRET_KEY` (at least 32 chars), `CAREERIQ_ENV=production`, `CAREERIQ_SERVE_FRONTEND=True`, `DATABASE_URL=sqlite:///./data/careeriq.db`.
3. **Notes on RAM & Persistence:**
   - PyTorch CPU + `all-MiniLM-L6-v2` + ChromaDB load lazily on the first upload/query (never at startup, so `/api/v1/health` stays responsive). On Render instances with 512 MB RAM, upgrading to a higher-memory plan (e.g., Standard) and attaching a persistent disk (updating `DATABASE_URL`, `UPLOAD_DIR`, and `CHROMADB_DIR` to the disk mount path) is recommended for production persistence.
