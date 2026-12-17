
from backend.src.github_rag.ingestion.document_processing import main as process_documents
from backend.src.github_rag.embeddings.embedding_model import embedding
from langchain_chroma import Chroma

from pathlib import Path
import pickle
from dotenv import load_dotenv

load_dotenv("./config.env")

DB_PATH = "./chroma_db"
CHUNK_PATH = "./chunks.pkl"
COLLECTION_NAME = "github_repositories"


def ingest_documents(chunks):

    print("\nProcessing repository documents...")

    

    print(f"Total chunks received: {len(chunks)}")

    if not chunks:
        raise ValueError("No document chunks received.")

    # Store chunks for BM25 retrieval
    with open(CHUNK_PATH, "wb") as file:
        pickle.dump(chunks, file)

    print("\nGenerating embeddings and storing in ChromaDB...")

    vectorstore = Chroma.from_documents(
        documents=chunks,
        embedding=embedding,
        collection_name=COLLECTION_NAME,
        persist_directory=DB_PATH
    )

    print("\n========== VECTOR STORE DETAILS ==========")

    print("Total stored chunks:", vectorstore._collection.count())
    print("Collection:", vectorstore._collection.name)
    print("Database location:", DB_PATH)

    print("\nIngestion completed successfully!")


if __name__ == "__main__":
    ingest_documents()
