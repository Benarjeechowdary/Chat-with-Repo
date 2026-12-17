import asyncio

from backend.src.github_rag.generation.rag_chain import answer_question
from backend.src.github_rag.retrieval.hybrid_retrieval import (
    get_hybrid_retriever
)


async def main():
    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

<<<<<<< HEAD
    repo_url=input("enter the repository url: ")
    print("Getting files and data from the repository url..")
    print()
    data =ingest_repository(repo_url)
    print("Converting the data into langchain document objects and creating chunks of the content")
    print()
    chunks=process(data)
    print("converting chunks into embeddings and storing in vector store")
    print()
    ingest_documents(chunks)
    print("Git hub repository ingestion completed!!")
=======
    user_id = await asyncio.to_thread(input, "Enter user ID: ")
    repo_id = await asyncio.to_thread(input, "Enter repository ID: ")
>>>>>>> 081a729163ac611b5b0ddbfd7b83c0b89f6b7707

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
