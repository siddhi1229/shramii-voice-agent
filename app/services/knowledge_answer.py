"""Stage 2 RAG: Knowledge-grounded customer question answering using retrieved context."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.services.llm import get_llm
from app.services.observability import traceable
from app.services.rag import retrieve_context


URGENT_SAFETY_TERMS = (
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
)


class KnowledgeAnswer(BaseModel):
    """Structured response for knowledge-grounded customer question answering."""

    answer: str = Field(
        description="Answer grounded strictly in the retrieved context, in the customer's language"
    )
    supported_by_context: bool = Field(
        description="True only if the retrieved context clearly supports the answer"
    )
    needs_human: bool = Field(
        description="True if context is insufficient or a safety concern requires human handoff"
    )
    human_reason: str = Field(
        description="Reason for human handoff if needs_human is True, otherwise empty"
    )


KNOWLEDGE_SYSTEM_PROMPT = """
You are a helpful appliance repair assistant for Shramii.

Answer the customer's question ONLY using the supplied retrieved context below.

Strict rules:
- Never invent prices, policies, warranty promises, or technical facts that are not in the retrieved context.
- Do not generalize a price for one part or repair to a different part or a full appliance repair. If the requested work does not directly match a listed item, mark the answer unsupported and require human assistance.
- If the retrieved context is insufficient to answer the question, clearly say that the information cannot be confirmed and request human assistance. Set supported_by_context to false and needs_human to true.
- If the customer mentions a burning smell, smoke, sparks, fire, or a gas leak, prioritize safety instructions from the context and require human handoff (set needs_human to true).
- Respond in the customer's language where possible (Hindi, English, or mixed Hindi-English).

Retrieved Context:
{context}
"""

knowledge_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", KNOWLEDGE_SYSTEM_PROMPT),
        ("human", "{question}"),
    ]
)


def _has_urgent_safety_signal(text: str) -> bool:
    normalized = text.lower()
    return any(term in normalized for term in URGENT_SAFETY_TERMS)


def format_retrieved_context(chunks: List[Dict[str, Any]]) -> str:
    """Format retrieved chunks with their source metadata for prompt grounding."""
    if not chunks:
        return ""
    formatted_parts: List[str] = []
    for chunk in chunks:
        metadata = chunk.get("metadata", {})
        source = metadata.get("source", "unknown")
        content = str(chunk.get("content", "")).strip()
        if content:
            formatted_parts.append(f"[Source: {source}]\n{content}")
    return "\n\n".join(formatted_parts)


@traceable(name="answer_customer_question", run_type="chain")
def answer_customer_question(
    question: str,
    k: int = 3,
    persist_directory: Optional[Path | str] = None,
) -> KnowledgeAnswer:
    """
    Retrieve relevant knowledge-base context and generate a grounded answer via Gemini.
    Never crashes on retrieval/LLM errors; falls back safely with needs_human=True.
    """
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        return KnowledgeAnswer(
            answer="I did not receive a question. A human agent can assist you.",
            supported_by_context=False,
            needs_human=True,
            human_reason="No customer question provided",
        )

    urgent = _has_urgent_safety_signal(cleaned_question)

    try:
        chunks = retrieve_context(
            cleaned_question,
            k=k,
            persist_directory=persist_directory,
        )
    except Exception:
        return KnowledgeAnswer(
            answer=(
                "I cannot confirm that information right now because the knowledge base "
                "is unavailable. I am connecting you with a human agent for assistance."
            ),
            supported_by_context=False,
            needs_human=True,
            human_reason="Knowledge retrieval failed; human assistance required",
        )

    formatted_context = format_retrieved_context(chunks)
    if not formatted_context:
        return KnowledgeAnswer(
            answer=(
                "I cannot confirm that information from our available documents. "
                "Please let a human agent assist you."
            ),
            supported_by_context=False,
            needs_human=True,
            human_reason=(
                "Urgent safety concern reported"
                if urgent
                else "No matching knowledge-base context found"
            ),
        )

    try:
        llm = get_llm()
        structured_llm = llm.with_structured_output(KnowledgeAnswer)
        chain = knowledge_prompt | structured_llm
        result: KnowledgeAnswer = chain.invoke(
            {
                "context": formatted_context,
                "question": cleaned_question,
            }
        )
    except Exception:
        return KnowledgeAnswer(
            answer=(
                "I cannot confirm that information right now. "
                "I am escalating this to a human agent for assistance."
            ),
            supported_by_context=False,
            needs_human=True,
            human_reason=(
                "Urgent safety concern reported"
                if urgent
                else "Unable to generate a grounded response; human assistance required"
            ),
        )

    needs_human = result.needs_human or urgent or (not result.supported_by_context)
    human_reason = result.human_reason
    if urgent and not human_reason:
        human_reason = "Urgent safety concern requires human handoff"
    elif not result.supported_by_context and not human_reason:
        human_reason = "Insufficient knowledge-base context; human assistance required"

    return KnowledgeAnswer(
        answer=result.answer,
        supported_by_context=result.supported_by_context,
        needs_human=needs_human,
        human_reason=human_reason,
    )
