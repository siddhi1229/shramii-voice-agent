"""Unit tests for Stage 2 RAG knowledge answering (no live network/API calls)."""

from unittest.mock import MagicMock

from app.agents.detail_agent import detail_agent
from app.services.knowledge_answer import (
    KnowledgeAnswer,
    answer_customer_question,
    format_retrieved_context,
)


def _mock_llm_returning(monkeypatch, response: KnowledgeAnswer):
    mock_chain = MagicMock()
    mock_chain.invoke.return_value = response

    mock_llm = MagicMock()
    mock_llm.with_structured_output.return_value = MagicMock()

    monkeypatch.setattr("app.services.knowledge_answer.get_llm", lambda: mock_llm)
    monkeypatch.setattr(
        "app.services.knowledge_answer.knowledge_prompt",
        MagicMock(__or__=MagicMock(return_value=mock_chain)),
    )
    return mock_chain


def test_washing_machine_drain_pump_price_retrieves_price_list_context(monkeypatch):
    captured_contexts = []

    def fake_retrieve(question, k=3, persist_directory=None):
        return [
            {
                "content": "## Washing Machine Repair (Fictional Demo)\n- Drain pump cleaning or unclogging: ₹350 – ₹550",
                "metadata": {"source": "data/price_list.md", "chunk_index": 8},
                "score": 0.42,
            }
        ]

    monkeypatch.setattr("app.services.knowledge_answer.retrieve_context", fake_retrieve)
    mock_chain = _mock_llm_returning(
        monkeypatch,
        KnowledgeAnswer(
            answer="In our fictional demo price list, drain pump cleaning or unclogging is ₹350 – ₹550.",
            supported_by_context=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = answer_customer_question("What is the price for washing machine drain pump cleaning?")
    invoked_payload = mock_chain.invoke.call_args[0][0]
    captured_contexts.append(invoked_payload["context"])

    assert "[Source: data/price_list.md]" in captured_contexts[0]
    assert "₹350" in captured_contexts[0]
    assert result.supported_by_context is True
    assert result.needs_human is False


def test_faq_question_retrieves_faq_context(monkeypatch):
    def fake_retrieve(question, k=3, persist_directory=None):
        return [
            {
                "content": "## Service Visit Process\nWhen a demo appointment is confirmed, a technician is assigned.",
                "metadata": {"source": "data/faq.md", "chunk_index": 3},
                "score": 0.35,
            }
        ]

    monkeypatch.setattr("app.services.knowledge_answer.retrieve_context", fake_retrieve)
    mock_chain = _mock_llm_returning(
        monkeypatch,
        KnowledgeAnswer(
            answer="When a demo appointment is confirmed, a technician is assigned to your selected window.",
            supported_by_context=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = answer_customer_question("How does the service visit process work?")
    invoked_payload = mock_chain.invoke.call_args[0][0]

    assert "[Source: data/faq.md]" in invoked_payload["context"]
    assert result.supported_by_context is True
    assert result.needs_human is False


def test_unsupported_question_requests_human_handoff(monkeypatch):
    monkeypatch.setattr(
        "app.services.knowledge_answer.retrieve_context",
        lambda question, k=3, persist_directory=None: [
            {
                "content": "## Questions This Document Cannot Answer\nThis FAQ cannot answer questions about live technician GPS location.",
                "metadata": {"source": "data/faq.md", "chunk_index": 7},
                "score": 0.50,
            }
        ],
    )
    _mock_llm_returning(
        monkeypatch,
        KnowledgeAnswer(
            answer="I cannot confirm live technician GPS location from our documents. A human agent will assist you.",
            supported_by_context=False,
            needs_human=True,
            human_reason="Requested information is not in the knowledge base",
        ),
    )

    result = answer_customer_question("Where is my technician's live GPS location right now?")

    assert result.supported_by_context is False
    assert result.needs_human is True
    assert result.human_reason


def test_unsupported_compressor_repair_price_uses_chroma_context(tmp_path, monkeypatch):
    question = "How much will it cost to repair my refrigerator compressor?"
    response = KnowledgeAnswer(
        answer=(
            "I cannot confirm the cost of repairing the compressor from our "
            "available price list. A human agent will assist you."
        ),
        supported_by_context=False,
        needs_human=True,
        human_reason="The requested compressor repair is not listed.",
    )
    mock_chain = _mock_llm_returning(monkeypatch, response)

    result = answer_customer_question(question, persist_directory=tmp_path)

    prompt_context = mock_chain.invoke.call_args[0][0]["context"]
    assert "[Source: data/price_list.md]" in prompt_context
    assert "compressor relay" in prompt_context.lower()
    assert result.supported_by_context is False
    assert result.needs_human is True
    assert "cannot confirm" in result.answer.lower()


def test_burning_smell_question_requires_human_handoff(monkeypatch):
    monkeypatch.setattr(
        "app.services.knowledge_answer.retrieve_context",
        lambda question, k=3, persist_directory=None: [
            {
                "content": "## Safety Instructions for Burning Smells, Smoke, Sparks, and Gas Leaks\nSwitch off the appliance immediately.",
                "metadata": {"source": "data/faq.md", "chunk_index": 5},
                "score": 0.25,
            }
        ],
    )
    _mock_llm_returning(
        monkeypatch,
        KnowledgeAnswer(
            answer="Please switch off the appliance immediately and keep a safe distance.",
            supported_by_context=True,
            needs_human=False,  # Even if LLM forgets, deterministic safety override enforces True
            human_reason="",
        ),
    )

    result = answer_customer_question("My washing machine has a burning smell, what should I do?")

    assert result.needs_human is True
    assert "safety" in result.human_reason.lower()


def test_hindi_or_mixed_language_preserves_customer_language(monkeypatch):
    monkeypatch.setattr(
        "app.services.knowledge_answer.retrieve_context",
        lambda question, k=3, persist_directory=None: [
            {
                "content": "## Inspection Charges (Fictional Demo)\n- Standard doorstep appliance inspection (demo rate): ₹199",
                "metadata": {"source": "data/price_list.md", "chunk_index": 0},
                "score": 0.30,
            }
        ],
    )
    _mock_llm_returning(
        monkeypatch,
        KnowledgeAnswer(
            answer="Fictional demo rate ke hisab se standard inspection charge ₹199 hai.",
            supported_by_context=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = answer_customer_question("Inspection charge kitna hai?")

    assert "₹199" in result.answer
    assert "hai" in result.answer.lower()
    assert result.supported_by_context is True


def test_retrieval_failure_produces_safe_fallback(monkeypatch):
    def broken_retrieve(question, k=3, persist_directory=None):
        raise RuntimeError("ChromaDB unavailable")

    monkeypatch.setattr("app.services.knowledge_answer.retrieve_context", broken_retrieve)

    result = answer_customer_question("What is the AC servicing price?")

    assert result.supported_by_context is False
    assert result.needs_human is True
    assert "human" in result.answer.lower()
    assert "retrieval failed" in result.human_reason.lower()


def test_detail_agent_price_question_does_not_overwrite_appointment_fields(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.answer_customer_question",
        lambda q: KnowledgeAnswer(
            answer="Demo inspection charge is ₹199.",
            supported_by_context=True,
            needs_human=False,
            human_reason="",
        ),
    )

    state = {
        "raw_detail_response": "What is the inspection charge?",
        "appliance_problem": "AC not cooling",
        "address_landmark": "Near Metro Gate 2",
        "preferred_time_slot": "10 AM - 12 PM",
        "transcript": [],
    }
    update = detail_agent(state)

    assert update["call_message"] == "Demo inspection charge is ₹199."
    assert "appliance_problem" not in update
    assert "address_landmark" not in update
    assert "preferred_time_slot" not in update
    assert update["workflow_status"] == "question_answered"


def test_format_retrieved_context_includes_source():
    formatted = format_retrieved_context(
        [{"content": "Sample text", "metadata": {"source": "data/faq.md"}}]
    )
    assert formatted == "[Source: data/faq.md]\nSample text"
