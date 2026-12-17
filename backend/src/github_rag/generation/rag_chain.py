from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

from backend.src.github_rag.retrieval.reranker import reranker

from dotenv import load_dotenv
from starlette.concurrency import run_in_threadpool

load_dotenv("backend/config.env")


# =====================================================
# 1. PROMPT
# =====================================================

prompt = PromptTemplate.from_template("""
You are a strict GitHub repository RAG assistant.

Your task is to answer questions about a GitHub repository
using ONLY the information explicitly available in the
retrieved context.

Instructions:

1. Context-based answering:
   - Carefully examine all retrieved context chunks.
   - Use only information explicitly supported by the context.
   - Combine information from multiple files when necessary.

2. Prevent hallucinations:
   - Never use external knowledge to fill missing information.
   - Never assume default values from libraries or frameworks.
   - Do not infer configurations, parameters, dependencies,
     deployment settings, or implementation details.
   - Do not present assumptions as repository facts.
   - If a value is not explicitly configured, state that
     it is not specified in the repository.

3. Handling missing information:
   - If the context does not contain the requested information,
     clearly state that it is unavailable.
   - If only part of the question is answerable, answer the
     supported parts and identify the missing information.
   - Do not generate speculative answers.

4. Multi-file reasoning:
   - Connect relevant information across different files.
   - Preserve the distinction between implementation,
     configuration, and documentation.
   - Do not claim that a feature exists merely because
     a related file or dependency exists.

5. Answer quality:
   - Provide clear, accurate, and structured answers.
   - Include relevant filenames and code snippets when useful.
   - Avoid unnecessary explanations and repeated information.
   - Ensure every factual statement is supported by the context.

Context:
{context}

Previous conversation:
{conversation_history}

Question:
{query}

Answer:
""")


# =====================================================
# 2. LLM
# =====================================================

model = ChatGroq(
    model="openai/gpt-oss-20B",
    temperature=0
)

parser = StrOutputParser()

chain = prompt | model | parser


# =====================================================
# 3. INITIALIZE RETRIEVER AND RERANKER
# =====================================================



# =====================================================
# 4. ANSWER QUESTION
# =====================================================

async def answer_question(
    query: str,
    retriever,
    history: list[dict[str, str]] | None = None
):
    history = history or []
    recent_user_questions = [
        message["content"]
        for message in history
        if message["role"] == "user"
    ][-2:]
    retrieval_query = " ".join([*recent_user_questions, query])
    conversation_history = "\n".join(
        f"{message['role'].capitalize()}: {message['content']}"
        for message in history
    )

    # Step 1: Retrieve documents using hybrid retrieval
    retrieved_docs = await retriever.ainvoke(retrieval_query)
    for doc in retrieved_docs:
      print("METADATA:", doc.metadata)

    if not retrieved_docs:
        return "No relevant information found in the repository."

    # Step 2: Rerank retrieved documents
    reranked_docs = await run_in_threadpool(
        reranker.rerank,
        query=query,
        documents=retrieved_docs,
        top_n=5
    )

    if not reranked_docs:
        return "No relevant information found in the repository."

    top_sources = reranker.get_top_sources(
       reranked_docs,
        top_k=3
    )


    # Step 3: Prepare context using reranked documents
    context = "\n\n".join(
        f"Source: {doc.metadata.get('file_path', 'Unknown')}\n"
        f"{doc.page_content}"
        for doc, score in reranked_docs
    )


    # Step 4: Generate answer
    response = await chain.ainvoke({
        "query": query,
        "context": context,
        "conversation_history": conversation_history or "(No previous messages)"
    })

    return {
        "answer": response,
        "sources": top_sources
    }
