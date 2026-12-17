from backend.src.github_rag.generation.rag_chain import answer_question
from backend.src.github_rag.ingestion.github_repo_ingestion import ingest_repository
from backend.src.github_rag.ingestion.document_processing import main as process
from backend.src.github_rag.ingestion.ingest import ingest_documents


def main():

    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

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


    while True:

        query = input("\nAsk your question (type exit to quit): ").strip()

        if query.lower() in ["exit", "quit"]:
            print("Thank you for using GitHub RAG Assistant!")
            break

        if not query:
            print("Please enter a valid question.")
            continue

        try:

            print("\nSearching repository...")

            response = answer_question(query)

            print("\n========== GENERATED ANSWER ==========")
            print(response)

        except Exception as e:
            print(f"\nError: {e}")


if __name__ == "__main__":
    main()