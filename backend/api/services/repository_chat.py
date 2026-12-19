from uuid import UUID

from starlette.concurrency import run_in_threadpool


def collection_name_for_repository(repository_id: UUID) -> str:
    return f"github_repo_{repository_id.hex}"


def _load_ingestion_dependencies():
    from backend.src.github_rag.ingestion.document_processing import (
        chunk_documents,
        create_documents,
    )
    from backend.src.github_rag.ingestion.github_repo_ingestion import (
        ingest_repository,
    )
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    return ingest_repository, create_documents, chunk_documents, get_vectorstore


async def ingest_repository_content(repo_url: str, collection_name: str):
    (
        ingest_repository,
        create_documents,
        chunk_documents,
        get_vectorstore,
    ) = await run_in_threadpool(_load_ingestion_dependencies)

    repository_data = await ingest_repository(repo_url)
    documents = await run_in_threadpool(create_documents, repository_data)
    if not documents:
        raise ValueError("The repository contains no supported text files.")

    chunks = await run_in_threadpool(chunk_documents, documents)
    if not chunks:
        raise ValueError("No searchable chunks were created from the repository.")

    vectorstore = await run_in_threadpool(get_vectorstore, collection_name)
    await run_in_threadpool(vectorstore.delete_collection)

    vectorstore = await run_in_threadpool(get_vectorstore, collection_name)
    await vectorstore.aadd_documents(chunks)

    return repository_data, len(chunks)


def _load_answer_dependencies():
    from backend.src.github_rag.generation.rag_chain import answer_question
    from backend.src.github_rag.retrieval.hybrid_retrieval import (
        get_hybrid_retriever,
    )
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    return answer_question, get_hybrid_retriever, get_vectorstore


def _load_vectorstore_dependency():
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    return get_vectorstore


async def delete_repository_index(repository_id: UUID):
    get_vectorstore = await run_in_threadpool(_load_vectorstore_dependency)
    vectorstore = await run_in_threadpool(
        get_vectorstore,
        collection_name_for_repository(repository_id),
    )
    await run_in_threadpool(vectorstore.delete_collection)


def _build_documents(chunks, metadata):
    from langchain_core.documents import Document

    return [
        Document(page_content=content, metadata=chunk_metadata or {})
        for content, chunk_metadata in zip(chunks, metadata)
        if content
    ]


async def answer_repository_question(
    repository_id: UUID,
    question: str,
):
    (
        answer_question,
        get_hybrid_retriever,
        get_vectorstore,
    ) = await run_in_threadpool(_load_answer_dependencies)

    collection_name = collection_name_for_repository(repository_id)
    vectorstore = await run_in_threadpool(get_vectorstore, collection_name)
    stored_chunks = await run_in_threadpool(
        vectorstore.get,
        include=["documents", "metadatas"],
    )
    chunks = stored_chunks["documents"] or []
    metadata = stored_chunks["metadatas"] or [{} for _ in chunks]
    documents = await run_in_threadpool(_build_documents, chunks, metadata)
    if not documents:
        raise RuntimeError("No indexed repository content is available.")

    retriever = await get_hybrid_retriever(
        collection_name=collection_name,
        documents=documents,
    )
    return await answer_question(question, retriever=retriever)
