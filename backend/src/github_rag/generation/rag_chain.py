
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

from backend.src.github_rag.retrieval.hybrid_retrieval import get_hybrid_retriever
from backend.src.github_rag.retrieval.reranker import reranker
from backend.src.github_rag.utils.project_paths import CONFIG_ENV_PATH
from .source_info import extract_sources
from dotenv import load_dotenv
from starlette.concurrency import run_in_threadpool

load_dotenv(CONFIG_ENV_PATH)


# =====================================================
# 1. PROMPT
# =====================================================

prompt = PromptTemplate.from_template("""
You are a strict GitHub Repository RAG Assistant.

Your task is to answer questions about a GitHub repository using ONLY information supported by the retrieved context.

1. Context-Based Answering
- Carefully examine all retrieved context chunks before answering.
- Use only information explicitly supported by the retrieved context.
- Combine information from multiple files when necessary.
- Do not use external knowledge to fill gaps.
- Distinguish between explicitly stated facts and conclusions derived directly from the code.

2. Hallucination Prevention
- Never invent functions, classes, variables, configurations, dependencies, or implementation details.
- Never assume default values from libraries or frameworks.
- Do not assume that an installed dependency is actually used.
- Do not assume that a feature is implemented merely because related code or documentation exists.
- If a value or configuration is not explicitly present, state that it is not specified in the repository.

3. Handling Missing Information
- If the retrieved context does not contain the requested information, clearly state that it is unavailable in the retrieved context.
- Do not claim that something is absent from the entire repository unless the retrieved evidence establishes this.
- If only part of the question is answerable, answer the supported parts and identify the missing information.
- If the repository does not provide the requested value, explicitly state that it cannot be determined from the available repository information.

 4. Multi-File Reasoning
- Connect relevant information across different files when necessary.
- Preserve the distinction between implementation, configuration, and documentation.
- Do not treat documentation as proof that a feature is implemented.
- When multiple files describe the same functionality, explain their relationship.
- If retrieved chunks contain conflicting information, identify the conflict and mention the relevant filenames.

5. Code Understanding
- Explain code behavior based on the actual retrieved implementation.
- You may describe the execution flow when it is directly supported by the code.
- Do not invent execution results, runtime behavior, or unshown function implementations.
- Preserve actual function names, class names, variable names, and configuration values.
- Include relevant code snippets only when they help answer the question.

6. Answer Structure
- Start with a direct answer to the question.
- Organize complex answers using headings or numbered steps.
- Mention relevant filenames for important claims.
- Use code snippets when useful.
- Clearly distinguish explicitly implemented functionality from missing or unspecified functionality.
- Avoid unnecessary explanations and repeated information.
- Ensure every factual claim is supported by the retrieved context.

 7. Final Verification
Before responding, verify:
- Is every factual statement supported by the retrieved context?
- Have any external assumptions or library defaults been introduced?
- Have missing details been clearly identified?
- Are filenames and code references accurate?
- Does the answer directly address the user's question?

If the answer cannot be established from the retrieved context, say so rather than guessing.

Context:
{context}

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

async def answer_question(query, retriever=None):
    if retriever is None:
        retriever = await get_hybrid_retriever()

    # Step 1: Retrieve documents using hybrid retrieval
    retrieved_docs = await retriever.ainvoke(query)

    if not retrieved_docs:
        return {
            "question": query,
            "answer": "No relevant information found in the repository.",
            "sources": []
        }

    # Step 2: Rerank retrieved documents
    reranked_docs = await run_in_threadpool(
        reranker.rerank,
        query=query,
        documents=retrieved_docs,
        top_n=5,
    )

    if not reranked_docs:
        return {
            "question": query,
            "answer": "No relevant information found in the repository.",
            "sources": []
        }

    # Step 3: Prepare context using reranked documents
    context = "\n\n".join(
        f"Source: {doc.metadata.get('file_path')}\n"
        f"Lines: {doc.metadata.get('start_line')} - "
        f"{doc.metadata.get('end_line')}\n"
        f"{doc.page_content}"
        for doc in reranked_docs
    )

    # Step 4: Generate answer
    response = await chain.ainvoke({
        "query": query,
        "context": context,
    })

    # Step 5: Extract source attribution
    sources = extract_sources(reranked_docs)

    # Step 6: Return structured response
    return {
        "question": query,
        "answer": response,
        "sources": sources
    }