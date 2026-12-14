import pickle
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[4]
GENERATION_DIR = Path(__file__).resolve().parent

for search_path in (PROJECT_ROOT, GENERATION_DIR):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))


def ingest_repository_for_chat(repository_url):
    from backend.src.github_rag.ingestion.github_repo_ingestion import (
        ingest_repository,
    )
    from backend.src.github_rag.ingestion.document_processing import (
        create_documents,
        chunk_documents,
    )

    repository_data = ingest_repository(repository_url)
    documents = create_documents(repository_data)

    if not documents:
        raise ValueError("The repository contains no supported text files.")

    chunks = chunk_documents(documents)

    if not chunks:
        raise ValueError("No searchable chunks were created from the repository.")

    from langchain_chroma import Chroma

    from backend.src.github_rag.embeddings.embedding_model import embedding
    from backend.src.github_rag.utils.project_paths import (
        CHROMA_DB_PATH,
        CHUNKS_PATH,
    )
    from backend.src.github_rag.vectorstore.vector_store import (
        COLLECTION_NAME,
        get_vectorstore,
    )

    get_vectorstore().delete_collection()

    with CHUNKS_PATH.open("wb") as chunks_file:
        pickle.dump(chunks, chunks_file)

    Chroma.from_documents(
        documents=chunks,
        embedding=embedding,
        collection_name=COLLECTION_NAME,
        persist_directory=str(CHROMA_DB_PATH),
    )

    from backend.src.github_rag.generation.rag_chain import answer_question

    return answer_question


def main():
    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

    answer_question = None

    while answer_question is None:
        repository_url = input(
            "\nPaste a public GitHub repository URL (or type exit to quit): "
        ).strip()

        if repository_url.lower() in {"exit", "quit"}:
            print("Thank you for using GitHub RAG Assistant!")
            return

        if not repository_url:
            print("Please enter a valid repository URL.")
            continue

        try:
            print("\nIngesting repository. Please wait...")
            answer_question = ingest_repository_for_chat(repository_url)
            print("\nIngestion complete. Ask questions about this repository.")
        except Exception as error:
            print(f"\nRepository ingestion failed: {error}")

    while True:
        query = input(
            "\nAsk a question (type exit to quit): "
        ).strip()

        if query.lower() in {"exit", "quit"}:
            print("Thank you for using GitHub RAG Assistant!")
            break

        if not query:
            print("Please enter a valid question.")
            continue

        try:
            print("\nSearching the selected repository...")
            response = answer_question(query)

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
    main()
