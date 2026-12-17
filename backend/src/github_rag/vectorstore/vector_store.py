
from pathlib import Path
from starlette.concurrency import run_in_threadpool

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever

# =====================================================
# 1. CONFIGURATION
# =====================================================

CHROMA_DIR = str(Path("./chroma_db").resolve())

COLLECTION_NAME = "github_repo_chunks"

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2",
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True}
)


# =====================================================
# 2. CREATE OR LOAD COMMON COLLECTION
# =====================================================

def get_vector_store():

    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=CHROMA_DIR
    )


# =====================================================
# 3. STORE REPOSITORY CHUNKS
# =====================================================

async def store_repository_chunks(documents: list):

    if not documents:
        raise ValueError("No document chunks available")

    repo_id = str(documents[0].metadata["repo_id"])
    user_id = str(documents[0].metadata["user_id"])

    # Validate metadata
    for doc in documents:

        if str(doc.metadata["repo_id"]) != repo_id:
            raise ValueError("Multiple repository IDs found")

        if str(doc.metadata["user_id"]) != user_id:
            raise ValueError("Multiple user IDs found")

    vector_store = get_vector_store()

    ids = [
        doc.metadata["chunk_id"]
        for doc in documents
    ]

    await vector_store.aadd_documents(
        documents=documents,
        ids=ids
    )

    return {
        "collection_name": COLLECTION_NAME,
        "repo_id": repo_id,
        "user_id": user_id,
        "chunks_stored": len(documents)
    }


async def delete_repository_chunks(user_id: str, repo_id: str):

    vector_store = get_vector_store()

    await vector_store.adelete(
        where={
            "$and": [
                {"user_id": str(user_id)},
                {"repo_id": str(repo_id)}
            ]
        }
    )


# =====================================================
# 4. LOAD COMMON COLLECTION
# =====================================================

def load_repository_store():

    return get_vector_store()


# =====================================================
# 5. GET REPOSITORY-SPECIFIC RETRIEVER
# =====================================================

async def get_repository_documents(user_id: str, repo_id: str):

    vector_store = get_vector_store()

    result = await run_in_threadpool(
        vector_store.get,
        where={
            "$and": [
                {"user_id": str(user_id)},
                {"repo_id": str(repo_id)}
            ]
        }
    )

    documents = []

    for content, metadata in zip(
        result["documents"],
        result["metadatas"]
    ):

        documents.append(
            Document(
                page_content=content,
                metadata=metadata
            )
        )

    return documents


async def get_bm25_retriever(user_id: str, repo_id: str):

    documents = await get_repository_documents(
        user_id,
        repo_id
    )

    if not documents:
        raise ValueError("No repository documents found")

    bm25_retriever = await run_in_threadpool(
        BM25Retriever.from_documents,
        documents
    )
    bm25_retriever.k=15

    return bm25_retriever


def get_vector_retriever(user_id: str, repo_id: str):

    vector_store = get_vector_store()

    return vector_store.as_retriever(
        search_kwargs={
            "k": 15,
            "filter": {
                "$and": [
                    {"user_id": str(user_id)},
                    {"repo_id": str(repo_id)}
                ]
            }
        }
    )
