from langchain_community.retrievers import BM25Retriever
from pathlib import Path
import pickle

CHUNK_PATH='./chunks.pkl'

def get_keyword_retriever():


    if not Path(CHUNK_PATH).exists():
        raise FileNotFoundError(
            "chunks.pkl not found. Run ingest.py first."
        )

    with open(CHUNK_PATH, "rb") as file:
        chunks = pickle.load(file)

    keyword_retriever = BM25Retriever.from_documents(chunks)

    keyword_retriever.k = 15

    return keyword_retriever
