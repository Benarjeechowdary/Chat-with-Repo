from langchain_chroma import Chroma
from backend.src.github_rag.embeddings.embedding_model import embedding
from backend.src.github_rag.utils.project_paths import CHROMA_DB_PATH

COLLECTION_NAME = "github_repositories"


def get_vectorstore(collection_name=COLLECTION_NAME):

    vectorstore = Chroma(
        collection_name=collection_name,
        embedding_function=embedding,
        persist_directory=str(CHROMA_DB_PATH)
    )

    return vectorstore