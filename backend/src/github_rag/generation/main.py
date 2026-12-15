from backend.src.github_rag.generation.rag_chain import answer_question


def main():

    print("\n===================================")
    print("   GITHUB REPOSITORY RAG ASSISTANT")
    print("===================================")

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