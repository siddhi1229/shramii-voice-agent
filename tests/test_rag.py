"""Unit and retrieval tests for Stage 1 RAG (app/services/rag.py)."""

import pytest

from app.services.rag import (
    build_vector_store,
    load_knowledge_documents,
    retrieve_context,
    split_documents,
)


def test_both_markdown_documents_load():
    docs = load_knowledge_documents()

    assert len(docs) == 2
    sources = {doc.metadata["source"] for doc in docs}
    assert sources == {"data/faq.md", "data/price_list.md"}
    assert all(doc.page_content for doc in docs)


def test_missing_knowledge_file_raises_clear_error(tmp_path):
    missing_file = tmp_path / "missing.md"
    with pytest.raises(FileNotFoundError, match="Knowledge-base file not found"):
        load_knowledge_documents([missing_file])


def test_chunk_creation_preserves_metadata():
    docs = load_knowledge_documents()
    chunks = split_documents(docs)

    assert len(chunks) > len(docs)
    assert all("source" in chunk.metadata for chunk in chunks)
    assert all("chunk_index" in chunk.metadata for chunk in chunks)


def test_washing_machine_question_retrieves_relevant_content(tmp_path):
    chroma_dir = tmp_path / "chroma_db"
    build_vector_store(persist_directory=chroma_dir)

    results = retrieve_context(
        "My washing machine drum is not spinning, what do technicians check?",
        k=3,
        persist_directory=chroma_dir,
    )

    assert len(results) == 3
    combined = " ".join(item["content"].lower() for item in results)
    assert "washing machine" in combined
    assert any(item["metadata"]["source"] == "data/faq.md" for item in results)


def test_price_question_retrieves_price_list_content(tmp_path):
    chroma_dir = tmp_path / "chroma_db"
    build_vector_store(persist_directory=chroma_dir)

    results = retrieve_context(
        "How much are the inspection charges and AC servicing prices?",
        k=3,
        persist_directory=chroma_dir,
    )

    assert len(results) == 3
    assert any(item["metadata"]["source"] == "data/price_list.md" for item in results)
    combined = " ".join(item["content"].lower() for item in results)
    assert "199" in combined or "ac servicing" in combined


def test_unsupported_question_retrieval_behavior(tmp_path):
    chroma_dir = tmp_path / "chroma_db"
    build_vector_store(persist_directory=chroma_dir)

    results = retrieve_context(
        "Where is my technician's live GPS location and can I get a refund on my invoice?",
        k=3,
        persist_directory=chroma_dir,
    )

    assert len(results) == 3
    # Retrieval should surface the explicit out-of-scope section or not fabricate GPS/refund answers
    combined = " ".join(item["content"].lower() for item in results)
    assert "cannot answer" in combined or "live technician gps" in combined
