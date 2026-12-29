# Shramii Voice AI Agent — Detailed Workflow Diagram

Source file: [workflow.mmd](workflow.mmd)

```mermaid
flowchart TD
    Start(["1. Incoming Simulated Call"]) --> Calling["2. Calling Agent: Read Keypad / Response"]

    Calling -->|"7 / invalid"| Invalid["3. Invalid Input<br/>customer_choice = invalid"]
    Calling -->|"empty / no_answer"| NoAnswer["4. No Answer<br/>customer_choice = no_answer"]
    Calling -->|"Do not call me again"| OptOut["5. Opt-Out<br/>do_not_call = True, opted_out"]
    Calling -->|"2 (Cancel)"| CancelPath["6a. Cancel Path"]
    Calling -->|"1 (Confirm) or 3 (Reschedule)"| DetailInput["6b. Detail Collection"]

    Invalid --> Decision["Decision Agent<br/>(final_decision = no_action)"]
    NoAnswer --> Decision
    OptOut --> Decision
    CancelPath --> CancelSlot["Release Slot & Check<br/>Waiting-List Allocation"] --> Persist

    DetailInput -->|"7. Typed Text"| TextOrQ{"8. Knowledge Question<br/>or Repair Details?"}
    DetailInput -->|"8. Audio File"| Transcribe["9. Transcribe Audio<br/>(Gemini)"]
    Transcribe -->|"Transcription Fails"| AudioFail["Audio Failure<br/>needs_human = True"] --> HumanReview
    Transcribe -->|"Transcription Succeeds"| TextOrQ

    TextOrQ -->|"FAQ / Price Question"| RAG["12. ChromaDB RAG + Gemini<br/>Grounded Answer"]
    RAG -->|"Unsupported / Safety"| EscalateRAG["13. Escalate Unsupported<br/>or Safety Question"] --> HumanReview
    RAG -->|"Supported"| Persist

    TextOrQ -->|"Repair Details"| Extract["10. Hindi/English Extraction<br/>(RepairDetails)"]
    Extract --> Urgent{"14. Urgent Safety<br/>burning/smoke/sparks/gas?"}
    Urgent -->|"Yes"| UrgentEscalate["Safety Instructions +<br/>High-Priority Escalation"] --> HumanReview
    Urgent -->|"No"| Valid{"11. Required Fields Clear<br/>& No Conflict?"}
    Valid -->|"No (missing/vague/conflict)"| NormalEscalate["Normal-Priority Escalation"] --> HumanReview
    Valid -->|"Yes"| TechCheck["15. Normalize Slot & Check<br/>Mock + PostgreSQL Availability"]

    TechCheck --> DoubleBook{"16. Free Technician<br/>Without Double-Booking?"}
    DoubleBook -->|"No (all occupied)"| FullEscalate["Full-Slot Escalation"] --> HumanReview
    DoubleBook -->|"Yes"| Confirmed["Assign Technician & Slot<br/>(confirmed / rescheduled)"] --> Persist

    HumanReview["19a. Human Review Node<br/>Create Pending HumanReviewTicket"] --> Persist["18. Dual-DB Persistence<br/>PostgreSQL first, then MongoDB"]
    Decision --> Persist

    Persist -->|"PostgreSQL Failure"| DBFail["Escalate to human_review<br/>(No false booking)"] --> End(["END"])
    Persist -->|"Success"| SuccessEnd(["19b. END (Confirmed / Cancelled /<br/>Rescheduled / Human Ticket)"])
```
