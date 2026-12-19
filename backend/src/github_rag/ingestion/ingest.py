import asyncio
import pickle
import sys
from pathlib import Path

from dotenv import load_dotenv

if __package__ in (None, ""):
    project_root = str(Path(__file__).resolve().parents[4])
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from backend.src.github_rag.ingestion.document_processing import (
    main as process_documents,
)
from backend.src.github_rag.utils.project_paths import (
    CHUNKS_PATH,
    CONFIG_ENV_PATH,
    CHROMA_DB_PATH,
)

load_dotenv(CONFIG_ENV_PATH)

COLLECTION_NAME = "github_repositories"


def _load_vectorstore_factory():
    from backend.src.github_rag.vectorstore.vector_store import get_vectorstore

    return get_vectorstore


def _save_chunks(chunks):
    with CHUNKS_PATH.open("wb") as file:
        pickle.dump(chunks, file)


async def ingest_documents():
    print("\nProcessing repository documents...")

    chunks = await asyncio.to_thread(process_documents)
    print(f"Total chunks received: {len(chunks)}")

    if not chunks:
        raise ValueError("No document chunks received.")

    await asyncio.to_thread(_save_chunks, chunks)

    print("\nGenerating embeddings and storing in ChromaDB...")
    get_vectorstore = await asyncio.to_thread(_load_vectorstore_factory)
    vectorstore = await asyncio.to_thread(
        get_vectorstore,
        COLLECTION_NAME,
    )
    await asyncio.to_thread(vectorstore.delete_collection)

    vectorstore = await asyncio.to_thread(
        get_vectorstore,
        COLLECTION_NAME,
    )
    await vectorstore.aadd_documents(chunks)

    stored_count = await asyncio.to_thread(vectorstore._collection.count)
    print("\n========== VECTOR STORE DETAILS ==========")
    print("Total stored chunks:", stored_count)
    print("Collection:", COLLECTION_NAME)
    print("Database location:", CHROMA_DB_PATH)
    print("\nIngestion completed successfully!")


if __name__ == "__main__":
    asyncio.run(ingest_documents())
