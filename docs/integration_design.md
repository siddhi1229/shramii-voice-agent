# Shramii Voice AI Agent — Integration Design

> **Scope:** The implemented system includes a text-simulated LangGraph workflow, Gemini extraction, ChromaDB RAG, PostgreSQL/MongoDB persistence, and LangSmith tracing hooks. Telephony, HTTP REST endpoints, webhooks, and the human operator console are proposed production integrations and are not implemented.

## A. External System Architecture

```mermaid
flowchart TB
    Customer["Customer"]

    subgraph Proposed["Proposed production integrations"]
        direction TB
        Telephony["Telephony Provider"]
        FastAPI["FastAPI Backend"]
        Console["Human Operator Console"]
    end

    subgraph Workflow["Implemented LangGraph workflow"]
        direction TB
        Calling["Calling Agent"]
        Detail["Detail Agent"]
        Decision["Decision Agent"]
        HumanReview["Human Review Node"]
        Persistence["Persistence Node"]
    end

    subgraph AI["AI and knowledge services"]
        direction TB
        Gemini["Gemini LLM"]
        RAG["RAG Retrieval"]
        Chroma[("ChromaDB<br/>FAQ and Price List")]
    end

    subgraph Databases["Implemented databases"]
        direction LR
        PostgreSQL[("PostgreSQL")]
        MongoDB[("MongoDB")]
    end

    LangSmith["LangSmith tracing"]

    Customer -.->|"Voice call (proposed)"| Telephony
    Telephony -.->|"Webhook events (proposed)"| FastAPI
    FastAPI -.->|"Workflow trigger (proposed)"| Calling
    HumanReview -.->|"Ticket review (proposed)"| Console

    Calling -->|"Confirm / reschedule"| Detail
    Calling -->|"Cancel / invalid / no answer / opt out"| Decision
    Detail --> Decision
    Detail --> Gemini
    Detail --> RAG
    RAG --> Chroma
    Decision -->|"Scheduled"| Persistence
    Decision -->|"Urgent / unclear / conflict"| HumanReview
    HumanReview --> Persistence
    Persistence --> PostgreSQL
    Persistence --> MongoDB

    Calling -->|"Trace"| LangSmith
    Detail -->|"Trace"| LangSmith
    Decision -->|"Trace"| LangSmith
    HumanReview -->|"Trace"| LangSmith

    classDef implemented fill:#E8F5E9,stroke:#2E7D32,color:#1B1B1B
    classDef proposed fill:#FFF3E0,stroke:#EF6C00,color:#1B1B1B
    classDef ai fill:#E3F2FD,stroke:#1565C0,color:#1B1B1B
    classDef database fill:#F3E5F5,stroke:#6A1B9A,color:#1B1B1B
    classDef external fill:#F5F5F5,stroke:#616161,color:#1B1B1B

    class Calling,Detail,Decision,HumanReview,Persistence,LangSmith implemented
    class Telephony,FastAPI,Console proposed
    class Gemini,RAG,Chroma ai
    class PostgreSQL,MongoDB database
    class Customer external
```

Solid arrows show implemented workflow, AI/knowledge, persistence, and tracing connections. Dashed arrows show proposed production integrations.

## B. Workflow and Test Scenarios

```mermaid
flowchart TD
    Start(["Customer visit starts"]) --> Calling["Calling Agent<br/>Collect keypad response"]
    Calling --> Response{"Customer response"}

    Response -->|"1: Confirm / 3: Reschedule"| Detail["Detail Agent<br/>Collect repair details<br/>T3: says they will not be home"]
    Response -->|"2: Cancel"| Decision["Decision Agent"]
    Response -->|"Invalid key: 7 (T1)"| Decision
    Response -->|"No answer (T2)"| Decision
    Response -->|"Do not call again (T8)"| Decision

    Detail --> Gemini["Gemini<br/>Extract structured JSON"]
    Gemini --> Validate{"Validate details and safety"}
    Validate -->|"Ambiguous request (T4)"| HumanReview["Human review"]
    Validate -->|"Burning smell / urgent (T6)"| HumanReview
    Validate -->|"FAQ or price question"| RAG["RAG retrieval"]
    Validate -->|"Clear repair details"| Decision

    RAG --> Chroma[("ChromaDB<br/>FAQ and Price List")]
    Chroma --> Supported{"Answer supported?"}
    Supported -->|"No: unknown repair cost (T7)"| HumanReview
    Supported -->|"Yes"| Decision

    Decision -->|"Confirm / reschedule"| Availability{"Technician available?"}
    Decision -->|"Cancel / invalid / no answer / opt out"| Persistence["Persistence Node"]
    Availability -->|"Yes: assign technician"| Confirmed["Appointment confirmed"]
    Availability -->|"No: requested slot full (T5)"| HumanReview

    Confirmed --> Persistence
    HumanReview --> Persistence
    Persistence --> PostgreSQL[("PostgreSQL<br/>Operational data")]
    Persistence --> MongoDB[("MongoDB<br/>Conversation and decision logs")]
```

The scenario labels identify assignment test inputs; they do not assert unverified test outcomes.

| ID | Assignment scenario |
| :--- | :--- |
| T1 | Invalid keypad input (`7`) |
| T2 | No answer |
| T3 | Customer confirms, then says they will not be home |
| T4 | Ambiguous request: “sometime after lunch, maybe” |
| T5 | Requested slot is full |
| T6 | Burning smell (urgent) |
| T7 | Unknown repair cost (unsupported RAG answer) |
| T8 | Do not call again (opt-out) |

## C. API Design (Proposed)

The following REST endpoints and response examples are proposed, not implemented. All examples use consistent mock IDs (`C001`, `V001`, `T001`, `HR-1234ABCD`).

| Action | Method & Endpoint | Request Body (JSON) | Response Body (JSON) |
| :--- | :--- | :--- | :--- |
| Start call / workflow | `POST /api/v1/calls/start` | `{"customer_id": "C001", "visit_id": "V001"}` | `{"call_id": "CALL-001", "status": "initiated"}` |
| Keypad response | `POST /api/v1/calls/V001/keypad` | `{"raw_call_response": "1"}` | `{"customer_choice": "confirm", "workflow_status": "awaiting_details"}` |
| Customer details / Q&A | `POST /api/v1/calls/V001/details` | `{"raw_detail_response": "AC not cooling near Metro Gate 2 at 10 AM - 12 PM"}` | `{"final_decision": "confirmed", "assigned_technician_id": "T001", "assigned_slot": "10 AM - 12 PM"}` |
| Fetch appointment | `GET /api/v1/appointments/V001` | `—` | `{"visit_id": "V001", "customer_id": "C001", "status": "confirmed", "assigned_technician_id": "T001"}` |
| Cancel / reschedule | `POST /api/v1/appointments/V001/modify` | `{"action": "cancel"}` | `{"visit_id": "V001", "final_decision": "cancelled"}` |
| List review tickets | `GET /api/v1/human-review/tickets?status=pending` | `—` | `{"tickets": [{"ticket_id": "HR-1234ABCD", "priority": "high", "status": "pending"}]}` |
| Update review ticket | `PATCH /api/v1/human-review/tickets/HR-1234ABCD` | `{"status": "resolved", "operator_notes": "Assigned T002"}` | `{"ticket_id": "HR-1234ABCD", "status": "resolved"}` |

## D. Webhook Design (Proposed)

- **Call events:** The telephony provider sends `POST /webhooks/telephony/events` for `call.answered`, `call.dtmf`, `call.speech`, `call.no_answer`, and `call.completed`.
- **DTMF and speech mapping:** DTMF digits map to `raw_call_response`; speech-to-text (STT) transcripts map to `raw_detail_response` and invoke the LangGraph workflow.
- **Duplicate handling:** Each webhook carries a unique `event_id`. The backend stores processed `event_id` keys (for example, in Redis or PostgreSQL) and returns `200 OK` idempotently for duplicates.
- **Authenticity:** Verify `X-Telephony-Signature` using HMAC-SHA256 over the raw body and `TELEPHONY_WEBHOOK_SECRET` before processing.
- **Timeouts and retries:** The webhook handler acknowledges within 2–3 seconds and processes long-running turns asynchronously. The provider retries failed `5xx` or timed-out deliveries with exponential backoff, up to 3 attempts.

## E. Database Mapping (Implemented)

- **PostgreSQL (`app/database/models.py`) — structured operational records:**
  - `customers`: `customer_id`, `customer_name`, `phone_number`, `do_not_call`
  - `technicians`: `technician_id`, `technician_name`, `skills`, `availability_status`
  - `appointments`: `visit_id`, `customer_id`, `appliance_problem`, `appointment_date`, `preferred_time_slot`, `assigned_technician_id`, `status`; includes partial unique index `uq_active_technician_slot`
  - `waiting_list`: `waiting_list_id`, `customer_id`, `appliance_problem`, `preferred_time_slot`, `status`
  - `human_review_tickets`: `ticket_id`, `customer_id`, `visit_id`, `priority`, `human_reason`, `status`
- **MongoDB (`app/database/mongo.py`) — conversational and event logs**, indexed on `customer_id`, `visit_id`, and `timestamp`:
  - `conversation_transcripts`
  - `extracted_details`
  - `decision_logs`
- **ChromaDB (`data/chroma_db`) —** separate local vector store for `faq.md` and `price_list.md` RAG retrieval.

## F. Failure Handling

| Failure mode | System behavior |
| :--- | :--- |
| **Gemini / API failure** | `answer_customer_question` catches exceptions and returns a safe fallback with `supported_by_context=False` and `needs_human=True`. |
| **RAG retrieval failure** | `retrieve_context` errors are caught in `knowledge_answer.py`; the workflow escalates to `human_review` without inventing answers. |
| **PostgreSQL failure** | `WorkflowPersistenceService` runs PostgreSQL **first**; a `ConnectionError` or `IntegrityError` returns `final_decision="human_review"`, `needs_human=True`, and `persistence_error`, preventing false booking confirmations. |
| **MongoDB failure** | MongoDB runs after PostgreSQL; failures are recorded in `persistence_warnings` without rolling back valid operational state. |
| **Duplicate webhook (proposed)** | Deduplicated by `event_id` so the workflow is not executed twice. |
| **Technician slot conflict** | PostgreSQL partial unique index `uq_active_technician_slot` raises `IntegrityError`, mapped to `DoubleBookingError` and escalated to `human_review`. |
| **Human-review escalation** | `human_review_node` builds a `HumanReviewTicket` (`high` for safety, `normal` otherwise) idempotently once per workflow. |

## G. Security and Privacy

- **Implemented:** API keys and database URIs (`GOOGLE_API_KEY`, `DATABASE_URL`, `MONGODB_URI`, `LANGSMITH_API_KEY`) are loaded from `.env` via `python-dotenv` and are never hardcoded or logged. `do_not_call` is tracked on `customers` and `VoiceAgentState`; minimal PII is stored in MongoDB and tickets.
- **Proposed (not yet implemented):** Webhook HMAC signature verification, operator authentication/RBAC for human-review ticket endpoints, and encrypted-at-rest production secret rotation.
