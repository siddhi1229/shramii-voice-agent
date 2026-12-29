# Shramii Voice AI Agent — System Architecture

> **Scope Notice:** This architecture reflects the **implemented** application (simulated keypad calls, audio-file transcription, LangGraph orchestration, Gemini extraction, ChromaDB RAG, PostgreSQL + MongoDB persistence, and LangSmith tracing). Live telephony/SIP/Twilio streaming and an operator web UI are proposed future integrations documented in [integration_design.md](integration_design.md).

## Architecture Diagram

Source file: [architecture.mmd](architecture.mmd)

```mermaid
flowchart LR
    Customer(["Customer"]) -->|"Keypad 1/2/3, text, or audio file"| CallingUI["Simulated Calling Interface<br/>(demo.py / state input)"]
    CallingUI --> CallingAgent["Calling Agent<br/>(app/agents/calling_agent.py)"]
    CallingAgent -->|"LangGraph Conditional Routing"| DetailAgent["Detail Agent<br/>(app/agents/detail_agent.py)"]

    subgraph DetailServices["Detail & Knowledge Services"]
        Audio["Audio Transcription (Optional)<br/>(app/services/audio_transcription.py)"]
        Gemini["Google Gemini<br/>(gemini-3.5-flash-lite)"]
        RAG["ChromaDB RAG Retrieval<br/>(app/services/rag.py + knowledge_answer.py)"]
        HF["Local HuggingFace Embeddings<br/>(all-MiniLM-L6-v2)"]
        KB[("Fictional Demo KB<br/>data/faq.md & data/price_list.md")]
        KB --> HF --> RAG
    end

    DetailAgent -->|"If audio_path provided"| Audio
    Audio --> Gemini
    DetailAgent -->|"Structured RepairDetails"| Gemini
    DetailAgent -->|"FAQ / Price Questions"| RAG
    RAG -->|"Grounded Answer"| Gemini

    DetailAgent --> DecisionAgent["Decision Agent<br/>(app/agents/decision_agent.py)"]
    CallingAgent -->|"cancel / invalid / no_answer / opt_out"| DecisionAgent

    subgraph Scheduling["Scheduling & Availability Validation"]
        Normalize["Time-Slot Normalization<br/>& Double-Booking Check"]
        WaitList["Waiting-List Allocation"]
    end

    DecisionAgent --> Scheduling
    Scheduling -->|"needs_human=True or<br/>final_decision=human_review"| HumanReview["Human Review Node<br/>(Pending HumanReviewTicket)"]

    subgraph Persistence["Dual-Database Persistence (WorkflowPersistenceService)"]
        PG[("PostgreSQL<br/>customers, technicians, appointments,<br/>waiting_list, human_review_tickets")]
        Mongo[("MongoDB<br/>conversation_transcripts,<br/>extracted_details, decision_logs")]
    end

    Scheduling -->|"confirmed / cancelled / rescheduled / no_action"| Persistence
    HumanReview --> Persistence

    LangSmith["LangSmith Observability<br/>(app/services/observability.py)"]
    CallingAgent -.->|"Traces"| LangSmith
    DetailAgent -.->|"Traces"| LangSmith
    Gemini -.->|"Traces"| LangSmith
    RAG -.->|"Traces"| LangSmith
```

## Database Relationship

- **PostgreSQL (`app/database/models.py`)** stores **structured operational records** (`customers`, `technicians`, `appointments`, `waiting_list`, `human_review_tickets`) with foreign keys and the partial unique index `uq_active_technician_slot` to prevent double-booking.
- **MongoDB (`app/database/mongo.py`)** stores **unstructured conversational & audit logs** (`conversation_transcripts`, `extracted_details`, `decision_logs`) linked by `customer_id` and `visit_id`, indexed on `customer_id`, `visit_id`, and `timestamp`.
- **ChromaDB (`data/chroma_db/`)** is kept separate for local vector similarity search over `data/faq.md` and `data/price_list.md`.
