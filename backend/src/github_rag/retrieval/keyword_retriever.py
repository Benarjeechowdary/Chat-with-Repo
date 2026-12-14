from langchain_community.retrievers import BM25Retriever
import pickle

from backend.src.github_rag.utils.project_paths import CHUNKS_PATH

def get_keyword_retriever(documents=None):
    if documents is None:
        if not CHUNKS_PATH.exists():
            raise FileNotFoundError(
                f"Chunk file not found: {CHUNKS_PATH}. Run ingestion first."
            )

        with CHUNKS_PATH.open("rb") as file:
            documents = pickle.load(file)

    keyword_retriever = BM25Retriever.from_documents(documents)

    keyword_retriever.k = 15

    return keyword_retriever
