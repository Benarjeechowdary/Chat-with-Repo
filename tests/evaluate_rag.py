import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_groq import ChatGroq

# Ensure project root is on sys.path when running `python -m tests.evaluate_rag`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / "backend" / "config.env")

# Update this import if your RAG chain file has a different name (e.g., `from rag_chain import answer_question, retriever`)
from backend.src.github_rag.generation.rag_chain import answer_question, retriever  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "eval_dataset.json"
OUTPUT_PATH = Path(__file__).resolve().parent / "eval_results1.json"

judge_llm = ChatGroq(model="openai/gpt-oss-120B", temperature=0)

judge_prompt = PromptTemplate.from_template("""
You are a strict evaluator for a GitHub repository RAG assistant.

Question: {question}
Is Answerable From Repo Context: {answerable}
Expected Answer: {expected_answer}

Retrieved Context:
{context}

Assistant Answer:
{actual_answer}

Evaluate two metrics on a 1 to 5 scale:
1. groundedness (1-5):
   - 5: Every fact in Assistant Answer is directly supported by Retrieved Context, OR when Is Answerable From Repo Context is false, the assistant clearly states the information is unavailable without fabricating details.
   - 3: Mostly grounded, with minor unsupported phrasing or slight over-inference.
   - 1: Invents facts/code/values not present in Retrieved Context or answers an unanswerable question as if known.
2. correctness (1-5):
   - 5: Captures all key facts/steps in Expected Answer (or accurately identifies what is missing).
   - 3: Partially correct or misses one or two details.
   - 1: Incorrect, off-topic, or fails to address the question.

Return ONLY valid JSON with keys: "groundedness", "correctness", "reason".
""")

judge_chain = judge_prompt | judge_llm | JsonOutputParser()


def extract_source_label(metadata: dict) -> str:
    if not isinstance(metadata, dict):
        return str(metadata)
    for key in ("source", "file_path", "filepath", "filename", "path"):
        if key in metadata and metadata[key]:
            return str(metadata[key])
    return str(metadata)


def check_source_hit(docs: list, expected_sources: list[str]) -> bool | None:
    if not expected_sources:
        return None
    retrieved_labels = " ".join(extract_source_label(d.metadata).lower() for d in docs)
    return any(exp.lower() in retrieved_labels for exp in expected_sources)


def run_evaluation(dataset_path: Path = DATASET_PATH, output_path: Path = OUTPUT_PATH) -> None:
    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    results = []
    for item in dataset:
        
            question = item["question"]
            expected_sources = item.get("expected_sources", [])

            docs = retriever.invoke(question)
            context_text = "\n\n".join(
                f"Metadata: {d.metadata}\nContent: {d.page_content}" for d in docs
            )

            start = time.perf_counter()
            actual_answer = answer_question(question)
            latency_sec = round(time.perf_counter() - start, 3)

            source_hit = check_source_hit(docs, expected_sources)

            scores = judge_chain.invoke({
                "question": question,
                "answerable": item.get("answerable", True),
                "expected_answer": item["expected_answer"],
                "context": context_text if context_text else "No documents retrieved.",
                "actual_answer": actual_answer,
            })

            groundedness = int(scores.get("groundedness", 0))
            correctness = int(scores.get("correctness", 0))

            row = {
                "id": item["id"],
                "category": item.get("category", "general"),
                "answerable": item.get("answerable", True),
                "question": question,
                "latency_sec": latency_sec,
                "num_retrieved_docs": len(docs),
                "source_hit": source_hit,
                "retrieved_sources": [extract_source_label(d.metadata) for d in docs],
                "actual_answer": actual_answer,
                "groundedness": groundedness,
                "correctness": correctness,
                "judge_reason": scores.get("reason", ""),
            }
            results.append(row)
            print(
                f"[{row['id']}] ground={groundedness}/5 | correct={correctness}/5 | "
                f"hit={source_hit} | {latency_sec}s"
            )

    total = len(results)
    avg_ground = sum(r["groundedness"] for r in results) / total
    avg_correct = sum(r["correctness"] for r in results) / total
    avg_latency = sum(r["latency_sec"] for r in results) / total

    hit_rows = [r["source_hit"] for r in results if r["source_hit"] is not None]
    hit_rate = (sum(1 for h in hit_rows if h) / len(hit_rows)) if hit_rows else None

    summary = {
        "total_questions": total,
        "avg_groundedness": round(avg_ground, 2),
        "avg_correctness": round(avg_correct, 2),
        "source_hit_rate": round(hit_rate, 2) if hit_rate is not None else None,
        "avg_latency_sec": round(avg_latency, 3),
    }

    payload = {"summary": summary, "results": results}
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print("\n--- Evaluation Summary ---")
    for k, v in summary.items():
        print(f"{k}: {v}")
    print(f"Saved full report to {output_path}")


if __name__ == "__main__":
    run_evaluation()