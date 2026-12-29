"""Stage 1 RAG service: document loading, chunking, local embeddings, and Chroma retrieval."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from langchain_chroma import Chroma
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_KNOWLEDGE_FILES: tuple[str, ...] = ("data/faq.md", "data/price_list.md")
DEFAULT_PERSIST_DIR = PROJECT_ROOT / "data" / "chroma_db"
COLLECTION_NAME = "shramii_knowledge_base"
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Each Markdown section in faq.md and price_list.md is ~150-450 chars;
# 500 chars keeps a full topic together while 80 chars (~16%) preserves boundary context.
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80


def _resolve_knowledge_paths(
    file_paths: Optional[Sequence[Path | str]] = None,
) -> List[Path]:
    """Resolve project-relative or explicit knowledge-base file paths."""
    raw_paths = file_paths if file_paths is not None else DEFAULT_KNOWLEDGE_FILES
    resolved: List[Path] = []
    for item in raw_paths:
        path = Path(item)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        resolved.append(path)
    return resolved


def load_knowledge_documents(
    file_paths: Optional[Sequence[Path | str]] = None,
) -> List[Document]:
    """Load Markdown knowledge-base files and preserve source metadata."""
    documents: List[Document] = []
    for path in _resolve_knowledge_paths(file_paths):
        if not path.exists():
            raise FileNotFoundError(f"Knowledge-base file not found: {path}")

        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"Knowledge-base file is empty: {path}")

        try:
            source_label = path.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            source_label = path.name

        documents.append(
            Document(
                page_content=text,
                metadata={"source": source_label},
            )
        )
    return documents


def split_documents(
    documents: Sequence[Document],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[Document]:
    """Split documents into overlapping chunks while preserving source metadata."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n## ", "\n\n", "\n", " ", ""],
    )
    chunks = splitter.split_documents(list(documents))
    for idx, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = idx
    return chunks


@lru_cache(maxsize=1)
def get_embeddings() -> HuggingFaceEmbeddings:
    """Load and cache the local HuggingFace sentence-transformer embedding model."""
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)


def _compute_index_hash(documents: Sequence[Document]) -> str:
    """Compute a deterministic hash of source contents and chunking settings."""
    hasher = hashlib.sha256()
    hasher.update(f"{EMBEDDING_MODEL_NAME}:{CHUNK_SIZE}:{CHUNK_OVERLAP}".encode("utf-8"))
    for doc in documents:
        hasher.update(str(doc.metadata.get("source", "")).encode("utf-8"))
        hasher.update(doc.page_content.encode("utf-8"))
    return hasher.hexdigest()


def build_vector_store(
    persist_directory: Optional[Path | str] = None,
    file_paths: Optional[Sequence[Path | str]] = None,
    force_rebuild: bool = False,
) -> Chroma:
    """
    Build or load the persistent local Chroma vector store.
    Skips re-embedding when the knowledge base hash matches the existing index.
    """
    documents = load_knowledge_documents(file_paths)
    content_hash = _compute_index_hash(documents)

    persist_path = Path(persist_directory) if persist_directory else DEFAULT_PERSIST_DIR
    persist_path.mkdir(parents=True, exist_ok=True)
    hash_file = persist_path / ".index_hash"

    embeddings = get_embeddings()
    vector_store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=str(persist_path),
    )

    if (
        not force_rebuild
        and hash_file.exists()
        and hash_file.read_text(encoding="utf-8").strip() == content_hash
        and vector_store._collection.count() > 0
    ):
        return vector_store

    chunks = split_documents(documents)
    chunk_ids = [
        f"{chunk.metadata.get('source', 'doc')}::chunk_{chunk.metadata['chunk_index']}"
        for chunk in chunks
    ]

    existing = vector_store.get()
    existing_ids = existing.get("ids", [])
    if existing_ids:
        vector_store.delete(ids=existing_ids)

    vector_store.add_documents(documents=chunks, ids=chunk_ids)
    hash_file.write_text(content_hash, encoding="utf-8")
    return vector_store


def retrieve_context(
    question: str,
    k: int = 3,
    persist_directory: Optional[Path | str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve the top-k relevant document chunks and metadata for a question."""
    if not question or not question.strip():
        return []

    vector_store = build_vector_store(persist_directory=persist_directory)
    results = vector_store.similarity_search_with_score(question.strip(), k=k)

    return [
        {
            "content": doc.page_content,
            "metadata": dict(doc.metadata),
            "score": float(score),
        }
        for doc, score in results
    ]
