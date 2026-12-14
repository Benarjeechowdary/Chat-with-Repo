from uuid import UUID


def collection_name_for_repository(repository_id: UUID) -> str:
    return f"github_repo_{repository_id.hex}"


def ingest_repository_content(repo_url: str, collection_name: str):
    from langchain_chroma import Chroma

    from backend.src.github_rag.embeddings.embedding_model import embedding
    from backend.src.github_rag.ingestion.document_processing import (
        chunk_documents,
        create_documents,
    )
    from backend.src.github_rag.ingestion.github_repo_ingestion import (
        ingest_repository,
    )
    from backend.src.github_rag.utils.project_paths import CHROMA_DB_PATH
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    repository_data = ingest_repository(repo_url)
    documents = create_documents(repository_data)
    if not documents:
        raise ValueError("The repository contains no supported text files.")

    chunks = chunk_documents(documents)
    if not chunks:
        raise ValueError("No searchable chunks were created from the repository.")

    get_vectorstore(collection_name).delete_collection()
    Chroma.from_documents(
        documents=chunks,
        embedding=embedding,
        collection_name=collection_name,
        persist_directory=str(CHROMA_DB_PATH),
    )
    return repository_data, len(chunks)


def answer_repository_question(
    repository_id: UUID,
    question: str,
):
    from langchain_core.documents import Document

    from backend.src.github_rag.retrieval.hybrid_retrieval import (
        get_hybrid_retriever,
    )
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    collection_name = collection_name_for_repository(repository_id)
    stored_chunks = get_vectorstore(collection_name).get(
        include=["documents", "metadatas"]
    )
    chunks = stored_chunks["documents"]
    metadata = stored_chunks["metadatas"] or [{} for _ in chunks]
    documents = [
        Document(page_content=content, metadata=chunk_metadata or {})
        for content, chunk_metadata in zip(chunks, metadata)
        if content
    ]
    if not documents:
        raise RuntimeError("No indexed repository content is available.")

    retriever = get_hybrid_retriever(
        collection_name=collection_name,
        documents=documents,
    )
    from backend.src.github_rag.generation.rag_chain import answer_question

    return answer_question(question, retriever=retriever)
