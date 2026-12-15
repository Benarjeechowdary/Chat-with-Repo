from langchain_chroma import Chroma
from backend.src.github_rag.embeddings.embedding_model import embedding

DB_PATH = "./chroma_db"
COLLECTION_NAME = "github_repositories"


def get_vectorstore():

    vectorstore = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embedding,
        persist_directory=DB_PATH
    )

    return vectorstore