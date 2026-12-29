# Shramii Voice AI Agent — Integration Design

> **Scope Notice:** The current project implements the **text-simulated LangGraph workflow, Gemini extraction, ChromaDB RAG, PostgreSQL/MongoDB persistence, and LangSmith tracing hooks**. Telephony, HTTP REST endpoints, webhooks, and operator UI auth below are **proposed production integrations** and are not yet implemented.

---

## A. External System Architecture

```text
[Telephony Provider (Proposed)] ──webhooks──▶ [FastAPI Backend (Proposed)]
                                                      │
                                                      ▼
                                       [LangGraph Workflow (Implemented)]
                                        calling_agent → detail_agent → decision_node
                                                      │                │
                                                      ▼                ▼
                                        [human_review_node]   [persistence_node]
                                                                │            │
                                                                ▼            ▼
                                                       [PostgreSQL]     [MongoDB]
                                                       (Implemented)   (Implemented)
                                                                │
                                                                ▼
                                                [Human Operator Console (Proposed)]
```

---

## B. API Design (Proposed)

All examples use consistent mock IDs (`C001`, `V001`, `T001`, `HR-1234ABCD`).

| Action | Method & Endpoint | Request Body (JSON) | Response Body (JSON) |
| :--- | :--- | :--- | :--- |
| Start call / workflow | `POST /api/v1/calls/start` | `{"customer_id": "C001", "visit_id": "V001"}` | `{"call_id": "CALL-001", "status": "initiated"}` |
| Keypad response | `POST /api/v1/calls/V001/keypad` | `{"raw_call_response": "1"}` | `{"customer_choice": "confirm", "workflow_status": "awaiting_details"}` |
| Customer details / Q&A | `POST /api/v1/calls/V001/details` | `{"raw_detail_response": "AC not cooling near Metro Gate 2 at 10 AM - 12 PM"}` | `{"final_decision": "confirmed", "assigned_technician_id": "T001", "assigned_slot": "10 AM - 12 PM"}` |
| Fetch appointment | `GET /api/v1/appointments/V001` | `—` | `{"visit_id": "V001", "customer_id": "C001", "status": "confirmed", "assigned_technician_id": "T001"}` |
| Cancel / reschedule | `POST /api/v1/appointments/V001/modify` | `{"action": "cancel"}` | `{"visit_id": "V001", "final_decision": "cancelled"}` |
| List review tickets | `GET /api/v1/human-review/tickets?status=pending` | `—` | `{"tickets": [{"ticket_id": "HR-1234ABCD", "priority": "high", "status": "pending"}]}` |
| Update review ticket | `PATCH /api/v1/human-review/tickets/HR-1234ABCD` | `{"status": "resolved", "operator_notes": "Assigned T002"}` | `{"ticket_id": "HR-1234ABCD", "status": "resolved"}` |

---

## C. Webhook Design (Proposed)

- **Call Events**: Telephony provider sends `POST /webhooks/telephony/events` for `call.answered`, `call.dtmf`, `call.speech`, `call.no_answer`, and `call.completed`.
- **Completion & Responses**: DTMF digits map to `raw_call_response`; STT transcripts map to `raw_detail_response` and invoke the LangGraph workflow.
- **Duplicate Handling**: Each webhook carries a unique `event_id`; the backend stores processed `event_id` keys (e.g., Redis/PostgreSQL) and returns `200 OK` idempotently on duplicates.
- **Authenticity**: Verify `X-Telephony-Signature` (HMAC-SHA256 over raw body using `TELEPHONY_WEBHOOK_SECRET`) before processing.
- **Timeouts & Retries**: Webhook handler acknowledges within 2–3s and processes long-running turns asynchronously; provider retries failed `5xx`/timeout deliveries with exponential backoff (up to 3 attempts).

---

## D. Database Mapping (Implemented)

- **PostgreSQL (`app/database/models.py`)** — Structured operational records:
  - `customers`: `customer_id`, `customer_name`, `phone_number`, `do_not_call`
  - `technicians`: `technician_id`, `technician_name`, `skills`, `availability_status`
  - `appointments`: `visit_id`, `customer_id`, `appliance_problem`, `appointment_date`, `preferred_time_slot`, `assigned_technician_id`, `status` (with partial unique index `uq_active_technician_slot`)
  - `waiting_list`: `waiting_list_id`, `customer_id`, `appliance_problem`, `preferred_time_slot`, `status`
  - `human_review_tickets`: `ticket_id`, `customer_id`, `visit_id`, `priority`, `human_reason`, `status`
- **MongoDB (`app/database/mongo.py`)** — Conversational & event logs (indexed on `customer_id`, `visit_id`, `timestamp`):
  - `conversation_transcripts`, `extracted_details`, `decision_logs`
- **ChromaDB (`data/chroma_db`)** — Separate local vector store for `faq.md` and `price_list.md` RAG retrieval.

---

## E. Failure Handling

| Failure Mode | System Behavior |
| :--- | :--- |
| **Gemini / API failure** | `answer_customer_question` catches exceptions and returns a safe fallback with `supported_by_context=False`, `needs_human=True`. |
| **RAG retrieval failure** | `retrieve_context` errors are caught in `knowledge_answer.py`; workflow escalates to `human_review` without inventing answers. |
| **PostgreSQL failure** | `WorkflowPersistenceService` runs PostgreSQL **first**; any `ConnectionError`/`IntegrityError` returns `final_decision="human_review"`, `needs_human=True`, and `persistence_error`, preventing false booking confirmations. |
| **MongoDB failure** | Runs after PostgreSQL; failures are recorded in `persistence_warnings` without rolling back valid operational state. |
| **Duplicate webhook (Proposed)** | Deduplicated by `event_id` so the workflow is not executed twice. |
| **Technician slot conflict** | PostgreSQL partial unique index `uq_active_technician_slot` raises `IntegrityError`, mapped to `DoubleBookingError` and escalated to `human_review`. |
| **Human-review escalation** | `human_review_node` builds a `HumanReviewTicket` (`high` for safety, `normal` otherwise) idempotently once per workflow. |

---

## F. Security and Privacy

- **Implemented**: API keys and DB URIs (`GOOGLE_API_KEY`, `DATABASE_URL`, `MONGODB_URI`, `LANGSMITH_API_KEY`) are loaded from `.env` via `python-dotenv` (never hardcoded or logged); `do_not_call` is tracked on `customers` and `VoiceAgentState`; minimal PII is stored in MongoDB/tickets.
- **Proposed (Not Yet Implemented)**: Webhook HMAC signature verification, operator authentication/RBAC for human-review ticket endpoints, and encrypted-at-rest production secret rotation.
