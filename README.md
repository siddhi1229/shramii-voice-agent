# Shramii Voice AI Agent

A multi-agent AI voice assistant for home appliance repair scheduling, customer Q&A, and safe human escalation—built with **LangGraph**, **LangChain**, **Google Gemini**, **ChromaDB RAG**, **PostgreSQL**, **MongoDB**, and **LangSmith**.

> **Implemented vs. Proposed Scope:** This repository implements **simulated keypad-based calls, typed English/Hindi/mixed-language input, and audio-file transcription** (`app/services/audio_transcription.py`). **Live telephony (SIP/Twilio streaming) and an operator web dashboard are not implemented** and are documented as proposed future integrations in [docs/integration_design.md](docs/integration_design.md).

---

## Problem Statement

Home appliance repair services receive high volumes of confirmation, rescheduling, cancellation, pricing, and urgent safety calls in English, Hindi, and mixed Hindi-English. Manual handling leads to missed follow-ups, double-booked technicians, inconsistent pricing answers, and delayed escalation of safety hazards.

## Proposed Solution

Shramii Voice AI Agent orchestrates three specialized agents inside a stateful **LangGraph** workflow:
- Automates call-outcome routing, bilingual detail extraction, and deterministic technician scheduling.
- Answers FAQ and repair-price questions strictly from retrieved knowledge-base documents (RAG), escalating unsupported questions instead of fabricating answers.
- Prevents technician double-booking at both the scheduling-logic and PostgreSQL database levels.
- Escalates urgent safety issues, incomplete/ambiguous details, and full-slot requests to structured human-review tickets.

---

## Key Features

- **Simulated Calling Agent**: Handles confirmation (`1`), cancellation (`2`), rescheduling (`3`), invalid keypad input, no-answer, and opt-out (`do not call me again`).
- **Bilingual Detail Extraction & Audio Transcription**: Extracts `appliance_problem`, `address_landmark`, `preferred_time_slot`, and `language` (`English`, `Hindi`, `Mixed`) via Gemini + Pydantic `RepairDetails`, with optional `.wav`/`.mp3`/`.m4a`/`.aac`/`.ogg`/`.flac` transcription.
- **Grounded RAG Q&A**: Uses local HuggingFace embeddings (`all-MiniLM-L6-v2`) + ChromaDB over `data/faq.md` and `data/price_list.md` to answer supported questions and escalate unsupported ones.
- **Deterministic Decision Agent & Double-Booking Prevention**: Normalizes equivalent time-slot formats (`"10 AM - 12 PM"`, `"10:00 AM - 12:00 PM"`, `"10 AM to 12 PM"`), checks mock + PostgreSQL active bookings, allocates cancelled slots to waiting-list customers, and enforces a PostgreSQL partial unique index (`uq_active_technician_slot`).
- **Human Handoff Tickets**: Generates `HumanReviewTicket` records (`priority="high"` for burning smell/smoke/sparks/fire/gas leak, `"normal"` otherwise, `status="pending"`).
- **Dual-Database Persistence & LangSmith Tracing**: Stores structured records in PostgreSQL, conversational/event logs in MongoDB, and traces in LangSmith.

---

## System Architecture & Diagrams

- **System Architecture Diagram**: [docs/architecture.md](docs/architecture.md) ([architecture.mmd](docs/architecture.mmd))
- **Detailed Workflow Diagram**: [docs/workflow.md](docs/workflow.md) ([workflow.mmd](docs/workflow.mmd))
- **Integration Design (Proposed APIs & Webhooks)**: [docs/integration_design.md](docs/integration_design.md)

### Agent & Component Responsibilities

| Component | Module | Responsibility |
| :--- | :--- | :--- |
| **Calling Agent** | `app/agents/calling_agent.py` | Interprets simulated keypad/call responses (`confirm`, `cancel`, `reschedule`, `invalid`, `no_answer`, `opt_out`). |
| **Detail Agent** | `app/agents/detail_agent.py` | Optional audio transcription, Gemini structured extraction (`RepairDetails`), conflict/safety detection, and RAG routing. |
| **Decision Agent** | `app/agents/decision_agent.py` | Deterministic scheduling, time-slot normalization, waiting-list allocation, and double-booking prevention (no LLM). |
| **RAG / Knowledge** | `app/services/rag.py`, `app/services/knowledge_answer.py` | Loads/chunks Markdown KB into ChromaDB and generates grounded `KnowledgeAnswer` responses. |
| **Human Handoff** | `app/graph.py` (`human_review_node`) | Builds idempotent `HumanReviewTicket` records when `needs_human=True` or `final_decision="human_review"`. |
| **Persistence** | `app/database/` | `PostgresRepository` (SQLAlchemy 2.x) + `MongoRepository` (PyMongo) coordinated by `WorkflowPersistenceService`. |

---

## Technology Stack

- **Orchestration**: `langgraph`, `langchain`, `langchain-core`
- **LLM & Audio**: `langchain-google-genai`, `google-genai` (`gemini-3.5-flash-lite`)
- **RAG & Embeddings**: `langchain-chroma`, `chromadb`, `langchain-text-splitters`, `sentence-transformers` (`all-MiniLM-L6-v2`)
- **Databases**: PostgreSQL 16 (`sqlalchemy>=2.0`, `psycopg2-binary`), MongoDB 7 (`pymongo`)
- **Observability & Validation**: `langsmith`, `pydantic`, `python-dotenv`, `pytest`

---

## Repository Structure

```text
shramii-voice-agent/
├── app/
│   ├── graph.py                 # LangGraph workflow, human_review_node, persistence_node
│   ├── state.py                 # VoiceAgentState TypedDict
│   ├── agents/
│   │   ├── calling_agent.py
│   │   ├── detail_agent.py
│   │   ├── decision_agent.py
│   │   └── schemas.py           # RepairDetails & HumanReviewTicket Pydantic models
│   ├── services/
│   │   ├── llm.py               # Gemini LLM factory
│   │   ├── audio_transcription.py
│   │   ├── rag.py               # ChromaDB document loader, splitter & retriever
│   │   ├── knowledge_answer.py  # Grounded RAG Q&A
│   │   └── observability.py     # LangSmith configuration
│   └── database/
│       ├── models.py            # SQLAlchemy 2.x models + uq_active_technician_slot
│       ├── postgres.py          # Engine, session factory & init_db
│       ├── mongo.py             # MongoRepository & indexes
│       └── repositories.py      # PostgresRepository & WorkflowPersistenceService
├── data/
│   ├── faq.md                   # Fictional demo FAQ
│   ├── price_list.md            # Fictional demo price list
│   ├── mock_data.py             # 3 mock technicians, appointments & waiting list
│   └── training_examples.jsonl  # 10 bilingual sample evaluation records
├── docs/                        # Architecture, workflow, integration, demo & audit docs
├── tests/                       # Automated pytest suite (76 tests)
├── demo.py                      # Interactive terminal demo
├── docker-compose.yml           # Local PostgreSQL 16 & MongoDB 7
├── requirements.txt
└── .env.example
```

---

## Setup Instructions (Python 3.11)

### Prerequisites
- Python **3.11**
- Docker Desktop (for local PostgreSQL and MongoDB)
- A Google Gemini API key (`GOOGLE_API_KEY`)
- Optional: a LangSmith API key (`LANGSMITH_API_KEY`)

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### Linux / macOS (Bash)
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your `GOOGLE_API_KEY`, `DATABASE_URL`, `MONGODB_URI`, and optional LangSmith keys. **Never commit `.env`.**

---

## Local Databases & Initialization

1. **Start PostgreSQL and MongoDB via Docker Compose**:
   ```bash
   docker compose up -d
   ```
   *(PostgreSQL is exposed on `localhost:5433`, MongoDB on `localhost:27017`.)*

2. **Initialize PostgreSQL tables and partial unique index**:
   ```bash
   python -c "from app.database import create_db_engine, init_db; init_db(create_db_engine())"
   ```

### Database Persistence Design
- **PostgreSQL (`app/database/models.py`)**: Stores `customers`, `technicians`, `appointments`, `waiting_list`, and `human_review_tickets`. Enforces double-booking prevention at the DB level via partial unique index `uq_active_technician_slot` on `(appointment_date, assigned_technician_id, preferred_time_slot) WHERE status != 'cancelled' AND assigned_technician_id IS NOT NULL`.
- **MongoDB (`app/database/mongo.py`)**: Stores `conversation_transcripts` (including audio transcriptions), `extracted_details`, and `decision_logs`, indexed on `customer_id`, `visit_id`, and `timestamp`.
- **Cross-DB Failure Handling**: PostgreSQL runs first; if it fails, `WorkflowPersistenceService` escalates to `human_review` so no false booking is reported. MongoDB failures after PostgreSQL success are recorded in `persistence_warnings`.

---

## Running the Demo & Audio Transcription

Run the interactive terminal demo:
```bash
python demo.py
```
- **Audio Transcription**: Choose `(A)` in `demo.py` (or pass `audio_path` in state) with a `.wav`, `.mp3`, `.m4a`, `.aac`, `.ogg`, or `.flac` file (up to 20 MB). `transcribe_audio_file()` transcribes the speech in its original language, logs it in `transcript` (`agent="audio_transcription"`), and passes it to detail extraction or RAG. If transcription fails, the workflow safely routes to `human_review`.
- **Simulation-Only Fallback**: If PostgreSQL and MongoDB are unavailable, `demo.py` runs in clearly labeled simulation-only mode without persisting.

### Sample Successful Booking Output (Verified)
```text
Customer ID         : DEMO_SUCCESS_01
Visit ID            : V_DEMO_54064A
Appliance Problem   : Refrigerator is not cooling
Address Landmark    : City Hospital
Preferred Time      : 10 AM - 12 PM
Language            : English
Final Decision      : confirmed
Assigned Technician : T001
Assigned Slot       : 10 AM - 12 PM
```

### Sample Human-Review Output
```text
Final Decision      : human_review
Human Review Reason : Incomplete or ambiguous repair details; human review required.
Human Review Ticket : {'ticket_id': 'HR-...', 'priority': 'normal', 'status': 'pending', ...}
```

---

## RAG & LangSmith Tracing

- **RAG & Unsupported-Answer Escalation**: `app/services/rag.py` chunks `data/faq.md` and `data/price_list.md` (`chunk_size=500`, `chunk_overlap=80`) into `data/chroma_db/`. `answer_customer_question()` grounds Gemini strictly in retrieved chunks and sets `supported_by_context=False`, `needs_human=True` whenever context is insufficient or a safety hazard is reported.
- **LangSmith Tracing**: Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, and `LANGSMITH_ENDPOINT` in `.env` (see `.env.example`). `configure_langsmith()` in `app/services/observability.py` enables tracing for LangGraph runs, Gemini calls, Detail Agent extraction, and RAG Q&A without logging secrets.

---

## Running Tests & Coverage Summary

```bash
.\.venv\Scripts\python.exe -m pytest tests/ -v
```

**Latest Verified Result:** **76 passed, 0 failed, 11 warnings** in **52.30s**, covering:
- All 8 assignment scenarios (`tests/test_assignment_scenarios.py`)
- Calling, Detail, and Decision Agent unit tests (`tests/test_calling_agent.py`, `test_detail_agent.py`, `test_decision_agent.py`)
- Grounded RAG & retrieval tests (`tests/test_rag.py`, `tests/test_knowledge_answer.py`)
- Human-handoff ticket tests (`tests/test_human_handoff.py`)
- PostgreSQL double-booking, MongoDB persistence & audio transcript tests (`tests/test_database.py`)
- LangSmith config & documentation checks (`tests/test_observability_and_docs.py`)
- State & end-to-end LangGraph workflow tests (`tests/test_state.py`, `tests/test_workflow.py`, `tests/test_llm_extraction.py`)

---

## Security & Privacy Considerations

- Credentials (`GOOGLE_API_KEY`, `DATABASE_URL`, `MONGODB_URI`, `LANGSMITH_API_KEY`) are loaded from `.env` and excluded by `.gitignore`.
- `do_not_call` is tracked on `customers` and `VoiceAgentState` to stop follow-ups on opt-out.
- `data/training_examples.jsonl` contains 10 fictional bilingual evaluation examples only (**no model training is performed**).

## Limitations & Future Improvements

- **Current Limitations**: Uses simulated keypad/text calls and local audio files rather than live telephony; `HumanReviewTicket` has no operator web UI yet; `data/faq.md` and `data/price_list.md` are fictional demo data.
- **Proposed Future Work**: Live telephony/webhook integration and authenticated operator review endpoints as outlined in [docs/integration_design.md](docs/integration_design.md).
