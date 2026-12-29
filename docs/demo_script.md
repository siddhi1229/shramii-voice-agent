# Shramii Voice AI Agent — 3-Minute Demo Script

## 0:00–0:20 — Problem and Project Introduction
- **On Screen**: Project root & `README.md` open in editor, terminal ready in `c:\Users\Siddhi\shramii-voice-agent`.
- **Narration**:
  > "Hi, this is the Shramii Voice AI Agent—an internship project for automating home appliance repair calls. Repair businesses handle confirmations, cancellations, rescheduling, pricing questions, and urgent safety issues in both Hindi and English. This system automates scheduling with LangGraph, Gemini, ChromaDB RAG, PostgreSQL, and MongoDB."

## 0:20–0:45 — Architecture and Agent Overview
- **On Screen**: Show `docs/architecture.md` and `docs/workflow.md`.
- **Narration**:
  > "The workflow is orchestrated by LangGraph with three agents: the Calling Agent handles simulated keypad responses and opt-outs; the Detail Agent transcribes optional audio and extracts structured Hindi/English details or answers FAQ/price questions via RAG; and the Decision Agent deterministically allocates technicians, prevents double-booking, and escalates edge cases to human review."

## 0:45–1:20 — Successful Booking Demonstration
- **Command**:
  ```powershell
  .\.venv\Scripts\python.exe demo.py
  ```
- **Inputs**:
  - Customer ID: `DEMO_LIVE_01`
  - Customer Name: `Aarav Sharma`
  - Keypad: `1` (Confirm)
  - Mode: `T`
  - Details: `My refrigerator is not cooling near City Hospital tomorrow 10 AM to 12 PM.`
- **Highlight on Screen**:
  - `Mode: Database Persistence Enabled (PostgreSQL + MongoDB)`
  - Normalized slot `10 AM - 12 PM`, `Final Decision: confirmed`, `Assigned Technician: T001`.

## 1:20–1:50 — Human-Review Demonstration
- **Command**:
  ```powershell
  .\.venv\Scripts\python.exe demo.py
  ```
- **Inputs**:
  - Customer ID: `DEMO_REVIEW_01`
  - Keypad: `1`, Mode: `T`
  - Details: `My washing machine is leaking, come sometime after lunch maybe.`
- **Highlight on Screen**:
  - `Final Decision: human_review`
  - `Human Review Ticket` with `status: 'pending'`, `priority: 'normal'`, and no fabricated address/time.
  - Explain: ambiguous time or missing landmark triggers human intervention instead of guessing.

## 1:50–2:20 — RAG and Knowledge Handling
- **Command**:
  ```powershell
  .\.venv\Scripts\python.exe -c "from app.services.knowledge_answer import answer_customer_question; print(answer_customer_question('What is the price for washing machine drain pump cleaning?')); print(answer_customer_question('How much does it cost to repair a commercial industrial chiller?'))"
  ```
- **Highlight on Screen**:
  - First call retrieves from `data/price_list.md` (`supported_by_context=True`).
  - Second call refuses to invent a price (`supported_by_context=False`, `needs_human=True`).

## 2:20–2:40 — PostgreSQL and MongoDB Persistence
- **Command**:
  ```powershell
  .\.venv\Scripts\python.exe -c "from app.database import create_db_engine, get_session_factory, PostgresRepository, MongoRepository; pg = PostgresRepository(get_session_factory(create_db_engine())); mongo = MongoRepository(uri='mongodb://localhost:27017', database_name='shramii_voice'); print('PG:', pg.get_customer('DEMO_SUCCESS_01').customer_name); print('Mongo transcripts:', len(mongo.get_transcripts('DEMO_SUCCESS_01')))"
  ```
- **Highlight on Screen**: Confirmed operational data in PostgreSQL and transcripts/details/decisions in MongoDB.

## 2:40–3:00 — Tests, LangSmith Tracing, Limitations & Conclusion
- **Command**:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ -v
  ```
- **On Screen**: `76 passed` test summary + LangSmith UI showing traces in `sharmii_voice_agent`.
- **Narration**:
  > "All 76 automated tests pass, and LangSmith traces capture both successful and escalated runs. Currently the project uses simulated keypad calls and audio-file transcription, with live telephony and an operator UI documented as proposed future work. Thank you!"

## Fallback Plan (If Gemini or Databases Are Unavailable)
- If Docker databases are down, `demo.py` automatically enters **Simulation-Only Mode** (no code change needed).
- If Gemini API is offline, run the mocked workflow/database test suites (`pytest tests/test_decision_agent.py tests/test_human_handoff.py tests/test_database.py -v`) to demonstrate all logic offline.
