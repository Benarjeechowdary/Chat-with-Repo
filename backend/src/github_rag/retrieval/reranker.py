
from sentence_transformers import CrossEncoder
from collections import defaultdict


class DocumentReranker:

    def __init__(self):
        self.model = CrossEncoder(
            "cross-encoder/ms-marco-MiniLM-L-6-v2"
        )

    # ==========================================
    # 1. RERANK DOCUMENTS
    # ==========================================

    def rerank(self, query, documents, top_n=10):

        if not documents:
            return []

        # Create query-document pairs
        pairs = [
            (query, doc.page_content)
            for doc in documents
        ]

        # Calculate relevance scores
        scores = self.model.predict(pairs)

        # Attach documents and scores
        ranked_documents = sorted(
            zip(documents, scores),
            key=lambda item: float(item[1]),
            reverse=True
        )

        # Return document-score pairs
        return [
            (doc, float(score))
            for doc, score in ranked_documents[:top_n]
        ]

    # ==========================================
    # 2. GET TOP UNIQUE SOURCES
    # ==========================================

    def get_top_sources(self, scored_docs, top_k=3):

        source_scores = defaultdict(list)

        for doc, score in scored_docs:

            filename = doc.metadata.get("file_path")

            if not filename:
                continue

            source_scores[filename].append(score)

        sources = []

        for filename, scores in source_scores.items():

            # Highest scoring chunk represents the file
            best_score = max(scores)

            sources.append({
                "filename": filename,
                "score": round(best_score, 4),
                "chunks": len(scores)
            })

        # Sort source files by relevance
        sources.sort(
            key=lambda x: x["score"],
            reverse=True
        )

        return sources[:top_k]


# ==========================================
# 3. INITIALIZE ONCE
# ==========================================

reranker = DocumentReranker()











