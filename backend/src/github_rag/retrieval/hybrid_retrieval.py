from langchain_classic.retrievers import EnsembleRetriever

from backend.src.github_rag.vectorstore.vector_store import get_vectorstore
from backend.src.github_rag.retrieval.keyword_retriever import get_keyword_retriever


def get_hybrid_retriever(
    collection_name="github_repositories",
    documents=None
):

    # Semantic retrieval
    vectorstore = get_vectorstore(collection_name)

    vector_retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 15}
    )

    # Keyword retrieval
    keyword_retriever = get_keyword_retriever(documents)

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