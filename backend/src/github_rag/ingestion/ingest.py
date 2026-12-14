
import sys
import pickle
from pathlib import Path

from dotenv import load_dotenv

if __package__ in (None, ""):
    project_root = str(Path(__file__).resolve().parents[4])
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from langchain_chroma import Chroma

from backend.src.github_rag.embeddings.embedding_model import embedding
from backend.src.github_rag.ingestion.document_processing import main as process_documents
from backend.src.github_rag.utils.project_paths import (
    CHROMA_DB_PATH,
    CHUNKS_PATH,
    CONFIG_ENV_PATH,
)

load_dotenv(CONFIG_ENV_PATH)

COLLECTION_NAME = "github_repositories"


def ingest_documents():

    print("\nProcessing repository documents...")

    chunks = process_documents()

    print(f"Total chunks received: {len(chunks)}")

    if not chunks:
        raise ValueError("No document chunks received.")

    # Store chunks for BM25 retrieval
    with CHUNKS_PATH.open("wb") as file:
        pickle.dump(chunks, file)

    print("\nGenerating embeddings and storing in ChromaDB...")

    vectorstore = Chroma.from_documents(
        documents=chunks,
        embedding=embedding,
        collection_name=COLLECTION_NAME,
        persist_directory=str(CHROMA_DB_PATH)
    )

    print("\n========== VECTOR STORE DETAILS ==========")

    print("Total stored chunks:", vectorstore._collection.count())
    print("Collection:", vectorstore._collection.name)
    print("Database location:", CHROMA_DB_PATH)

    print("\nIngestion completed successfully!")


if __name__ == "__main__":
    ingest_documents()
