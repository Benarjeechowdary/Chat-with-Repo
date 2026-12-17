from langchain_classic.retrievers import EnsembleRetriever

from backend.src.github_rag.vectorstore.vector_store import get_vector_retriever,get_bm25_retriever



async def get_hybrid_retriever(user_id: str, repo_id: str):

    # Semantic retrieval
    vector_retriever = get_vector_retriever(user_id,repo_id)

    # Keyword retrieval
    keyword_retriever = await get_bm25_retriever(user_id, repo_id)

    # Hybrid retrieval
    hybrid_retriever = EnsembleRetriever(
        retrievers=[
            vector_retriever,
            keyword_retriever
        ],
        weights=[0.5, 0.5],
        c=60
    )

    return hybrid_retriever