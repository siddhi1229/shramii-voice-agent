

from langchain_core.prompts import ChatPromptTemplate

from app.services.audio_transcription import transcribe_audio_file
from app.services.knowledge_answer import answer_customer_question
from app.services.llm import get_llm
from app.agents.schemas import RepairDetails


SYSTEM_PROMPT = """
You are a repair service detail collection agent.

Your task is to extract information from customer messages.

The customer may communicate in Hindi, English,
or a mixture of both.

Extract the following:

1. Appliance problem
2. Address landmark
3. Preferred time slot
4. Language

Rules:

- Translate Hindi responses into clear English
  when extracting the information.
- Do not invent missing information.
- If a time is vague or uncertain, mark
  details_complete as false.
- If information is missing, mark details_complete
  as false.
- If a customer reports a burning smell, smoke,
  sparks or a similar safety concern, mark
  needs_human as true.
- Explain the reason for human handoff.
- Never invent an address, landmark or appointment time.

Example:

Customer: "Come sometime after lunch, maybe."

The time is unclear. Do not invent a specific slot.
Set details_complete to false and needs_human to true.
"""


prompt = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "{customer_message}")
])


def extract_repair_details(customer_message: str):

    llm = get_llm()

    structured_llm = llm.with_structured_output(
        RepairDetails
    )

    chain = prompt | structured_llm

    result = chain.invoke({
        "customer_message": customer_message
    })

    return result


QUESTION_MARKERS = (
    "?",
    "how much",
    "what is",
    "what are",
    "do you",
    "is there",
    "can i ",
    "tell me about",
    "kitna",
    "kitne",
    "kya ",
    "kaise",
)


def _is_knowledge_question(text: str) -> bool:
    normalized = text.strip().lower()
    return any(marker in normalized for marker in QUESTION_MARKERS)


def detail_agent(state: dict) -> dict:

    audio_path = state.get("audio_path")
    customer_message = state.get("raw_detail_response", "")

    # If audio is provided, transcribe it before processing.
    if audio_path:
        try:
            customer_message = transcribe_audio_file(audio_path)
        except Exception:
            return {
                "details_complete": False,
                "needs_human": True,
                "human_reason": "Audio transcription failed; human follow-up required",
                "workflow_status": "human_review",
            }

    if audio_path:
        previous_transcript = list(state.get("transcript", []))
        previous_transcript.append({
            "agent": "audio_transcription",
            "audio_file": str(audio_path),
            "transcription": customer_message,
        })
    else:
        previous_transcript = list(state.get("transcript", []))

    customer_question = state.get("customer_question", "")
    if customer_message.strip():
        previous_transcript.append({
            "agent": "customer",
            "customer_input": customer_message,
            "event_type": "detail_response",
        })
    if str(customer_question).strip() and str(customer_question).strip() != customer_message.strip():
        previous_transcript.append({
            "agent": "customer",
            "customer_input": str(customer_question).strip(),
            "event_type": "question",
        })

    if not customer_message.strip() and not str(customer_question).strip():
        return {
            "details_complete": False,
            "needs_human": True,
            "human_reason": "No repair details provided"
        }

    # Handle explicit or standalone knowledge questions without overwriting appointment fields
    if str(customer_question).strip() or (
        customer_message.strip() and _is_knowledge_question(customer_message)
    ):
        question_text = str(customer_question).strip() or customer_message.strip()
        kb_result = answer_customer_question(question_text)
        transcript_entry = {
            "agent": "detail_agent_rag",
            "question": question_text,
            "answer": kb_result.answer,
            "supported_by_context": kb_result.supported_by_context,
        }

        update = {
            "raw_detail_response": customer_message,
            "call_message": kb_result.answer,
            "needs_human": kb_result.needs_human,
            "supported_by_context": kb_result.supported_by_context,
            "human_reason": kb_result.human_reason,
            "transcript": previous_transcript + [transcript_entry],
            "workflow_status": (
                "human_review" if kb_result.needs_human else "question_answered"
            ),
        }

        # If raw_detail_response was also provided separately alongside customer_question,
        # extract appointment details without letting the question overwrite them.
        if str(customer_question).strip() and customer_message.strip():
            details = extract_repair_details(customer_message)
            update.update(
                {
                    "appliance_problem": details.appliance_problem,
                    "address_landmark": details.address_landmark,
                    "preferred_time_slot": details.preferred_time_slot,
                    "language": details.language,
                    "details_complete": details.details_complete,
                    "needs_human": details.needs_human or kb_result.needs_human,
                    "human_reason": details.human_reason or kb_result.human_reason,
                }
            )
        return update

    # Detect safety and availability conflicts before relying on extraction.
    urgent_terms = [
        "burning smell",
        "burning odor",
        "burning odour",
        "burnt smell",
        "smoke",
        "sparks",
        "fire",
        "overheating",
        "overheated",
        "hot to the touch",
        "gas leak",
        "जलने की गंध",
        "धुआँ",
        "आग",
        "गैस लीक",
    ]

    conflict_terms = [
        "not be home",
        "won't be home",
        "will not be home",
        "not at home",
        "won't be available",
        "not available",
        "ghar par nahi",
        "घर पर नहीं",
    ]

    normalized_message = customer_message.lower()

    urgent = any(
        term in normalized_message
        for term in urgent_terms
    )
    conflict = any(
        term in normalized_message
        for term in conflict_terms
    )

    try:
        details = extract_repair_details(customer_message)
    except Exception as exc:
        if not urgent and not conflict:
            raise

        if urgent:
            human_reason = "Urgent appliance safety concern"
        else:
            human_reason = "Conflicting availability: customer will not be home"
        extraction_failure = type(exc).__name__
        previous_transcript.append({
            "agent": "detail_agent",
            "event_type": "extraction_failed",
            "reason": f"Detail extraction failed ({extraction_failure})",
        })
        result = {
            "raw_detail_response": customer_message,
            "details_complete": False,
            "needs_human": True,
            "human_reason": human_reason,
            "detail_extraction_error": extraction_failure,
            "workflow_status": "human_review",
            "transcript": previous_transcript,
        }
        if urgent:
            result["call_message"] = (
                "Safety first: please switch off the appliance at the wall socket or main breaker, "
                "keep a safe distance, and avoid touching exposed wiring. "
                "A human agent is taking over immediately."
            )
        return result

    needs_human = details.needs_human or urgent or conflict
    details_complete = False if conflict else details.details_complete

    if urgent:
        human_reason = "Urgent appliance safety concern"
        workflow_status = "human_review"
    elif conflict:
        human_reason = "Conflicting availability: customer will not be home"
        workflow_status = "human_review"
    else:
        human_reason = details.human_reason
        workflow_status = (
            "human_review"
            if details.needs_human
            else "details_collected"
            if details_complete
            else "details_incomplete"
        )

    result = {
        "raw_detail_response": customer_message,
        "appliance_problem": details.appliance_problem,
        "address_landmark": details.address_landmark,
        "preferred_time_slot": details.preferred_time_slot,
        "language": details.language,
        "details_complete": details_complete,
        "needs_human": needs_human,
        "human_reason": human_reason,
        "workflow_status": workflow_status,
        "transcript": previous_transcript,
    }

    if urgent:
        result["call_message"] = (
            "Safety first: please switch off the appliance at the wall socket or main breaker, "
            "keep a safe distance, and avoid touching exposed wiring. "
            "A human agent is taking over immediately."
        )

    return result
