
from sentence_transformers import CrossEncoder


class DocumentReranker:

    def __init__(self):
        self.model = CrossEncoder(
            "cross-encoder/ms-marco-MiniLM-L-6-v2"
        )

    def rerank(self, query, documents, top_n=5):

        if not documents:
            return []

        # Create question-document pairs
        pairs = [
            (query, doc.page_content)
            for doc in documents
        ]

        # Calculate relevance scores
        scores = self.model.predict(pairs)

        # Attach scores and sort documents
        ranked_documents = sorted(
            zip(documents, scores),
            key=lambda item: float(item[1]),
            reverse=True
        )

        # Return only the top relevant documents
        results = []

        for doc, score in ranked_documents[:top_n]:
            doc.metadata["rerank_score"] = float(score)
            results.append(doc)

        return results


# Initialize once and reuse
reranker = DocumentReranker()
