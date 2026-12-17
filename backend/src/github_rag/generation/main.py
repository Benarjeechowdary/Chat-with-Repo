import asyncio
import sys
from pathlib import Path
from uuid import UUID


PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


async def ingest_repository_for_chat(repository_url):
    from backend.api.services.repository_chat import (
        answer_repository_question,
        collection_name_for_repository,
        ingest_repository_content,
    )

    repository_id = UUID(int=0)
    collection_name = collection_name_for_repository(repository_id)
    await ingest_repository_content(repository_url, collection_name)

    async def answer(query):
        return await answer_repository_question(repository_id, query)

    return answer


async def main():
    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

    answer_question = None

    while answer_question is None:
        repository_url = (
            await asyncio.to_thread(
                input,
                "\nPaste a public GitHub repository URL (or type exit to quit): ",
            )
        ).strip()

        if repository_url.lower() in {"exit", "quit"}:
            print("Thank you for using GitHub RAG Assistant!")
            return

        if not repository_url:
            print("Please enter a valid repository URL.")
            continue

        try:
            print("\nIngesting repository. Please wait...")
            answer_question = await ingest_repository_for_chat(repository_url)
            print("\nIngestion complete. Ask questions about this repository.")
        except Exception as error:
            print(f"\nRepository ingestion failed: {error}")

    while True:
        query = (
            await asyncio.to_thread(
                input,
                "\nAsk a question (type exit to quit): ",
            )
        ).strip()

        if query.lower() in {"exit", "quit"}:
            print("Thank you for using GitHub RAG Assistant!")
            break

        if not query:
            print("Please enter a valid question.")
            continue

        try:
            print("\nSearching the selected repository...")
            response = await answer_question(query)

            print("\n========== GENERATED ANSWER ==========")
            print(response["answer"])

            print("\n========== SOURCE ATTRIBUTION ==========")
            sources = response.get("sources", [])

            if not sources:
                print("No source files available.")
            else:
                for index, source in enumerate(sources, start=1):
                    print(f"\nSource {index}")
                    print("File:", source["file_path"])
                    print(
                        "Lines:",
                        source.get("start_line"),
                        "-",
                        source.get("end_line"),
                    )
                    print("Chunk:", source.get("chunk_index"))
                    print("GitHub URL:", source.get("github_url"))

            print("\n" + "=" * 45)
        except Exception as error:
            print(f"\nError answering question: {error}")


if __name__ == "__main__":
    asyncio.run(main())
