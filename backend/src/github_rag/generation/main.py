import asyncio

from backend.src.github_rag.generation.rag_chain import answer_question
from backend.src.github_rag.retrieval.hybrid_retrieval import (
    get_hybrid_retriever
)


async def main():
    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

    user_id = await asyncio.to_thread(input, "Enter user ID: ")
    repo_id = await asyncio.to_thread(input, "Enter repository ID: ")

    try:
        retriever = await get_hybrid_retriever(user_id, repo_id)
    except Exception as error:
        print(f"\nUnable to load repository: {error}")
        return

    while True:
        query = (
            await asyncio.to_thread(
                input,
                "\nAsk your question (type exit to quit): "
            )
        ).strip()

        if query.lower() in {"exit", "quit"}:
            print("Thank you for using GitHub RAG Assistant!")
            break

        if not query:
            print("Please enter a valid question.")
            continue

        try:
            print("\nSearching repository...")
            response = await answer_question(query, retriever)

            print("\n========== GENERATED ANSWER ==========")
            print(response)
        except Exception as error:
            print(f"\nError: {error}")


if __name__ == "__main__":
    asyncio.run(main())
