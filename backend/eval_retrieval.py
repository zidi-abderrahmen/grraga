"""Retrieval-only evaluation against the pre-built markupsafe indexes."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .embeddings import MODEL_NAME, embed_query as default_embed_query
from .search import cosine_similarity, get_index, search_index

EVAL_DIR = Path(__file__).resolve().parent / "eval"
QUESTIONS_PATH = EVAL_DIR / "markupsafe_questions.json"
RESULTS_PATH = EVAL_DIR / "markupsafe_results.json"


def chunk_matches(chunk: dict[str, Any], expected: dict[str, Any]) -> bool:
    """Return True when a chunk defines the expected function in the expected file.

    The same definition check is used for both modes so merged code-aware
    chunks count once for each function they contain, and split continuations
    without the ``def`` line do not count in either mode.
    """
    if chunk.get("path") != expected["expected_file"]:
        return False
    expected_function = expected["expected_function"]
    match_name = expected.get("match_name") or expected_function.rsplit(".", 1)[-1]
    if not match_name:
        return False
    if "." in expected_function:
        pattern = rf"(?m)^[ \t]+def\s+{re.escape(match_name)}\b"
    else:
        pattern = rf"(?m)^def\s+{re.escape(match_name)}\b"
    return bool(re.search(pattern, chunk.get("text", "")))


def _full_ranking(
    index,
    query_vector: list[float],
) -> list[dict[str, Any]]:
    scored = [
        {
            "path": chunk.path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "symbol": chunk.symbol,
            "text": chunk.text,
            "score": cosine_similarity(query_vector, vector),
        }
        for chunk, vector in zip(index.chunks, index.vectors)
    ]
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored


def evaluate_mode(
    index,
    questions: list[dict[str, Any]],
    top_k: int,
    embed_query=None,
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    ranks: list[int | None] = []
    query_fn = embed_query or default_embed_query
    for question in questions:
        query_vector = query_fn(question["question"])
        chunks = search_index(
            index,
            question["question"],
            top_k=top_k,
            embed_query=lambda _question, vector=query_vector: vector,
        )
        top: list[dict[str, Any]] = []
        matched_rank: int | None = None
        for rank, chunk in enumerate(chunks, start=1):
            matched = chunk_matches(chunk, question)
            if matched and matched_rank is None:
                matched_rank = rank
            top.append(
                {
                    "rank": rank,
                    "path": chunk["path"],
                    "start_line": chunk["start_line"],
                    "end_line": chunk["end_line"],
                    "symbol": chunk.get("symbol", ""),
                    "score": round(float(chunk["score"]), 6),
                    "matches_expected": matched,
                }
            )
        full_matches = [
            {
                "rank": rank,
                "path": chunk["path"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"],
                "symbol": chunk.get("symbol", ""),
                "score": round(float(chunk["score"]), 6),
            }
            for rank, chunk in enumerate(
                _full_ranking(index, query_vector), start=1
            )
            if chunk_matches(chunk, question)
        ]
        overall_rank = full_matches[0]["rank"] if full_matches else None
        ranks.append(matched_rank)
        results.append(
            {
                "id": question["id"],
                "question": question["question"],
                "expected_file": question["expected_file"],
                "expected_function": question["expected_function"],
                "hit": matched_rank is not None,
                "rank": matched_rank,
                "overall_rank": overall_rank,
                "matching_chunks": full_matches,
                "top_5": top,
            }
        )
    total = len(questions)
    hits = sum(1 for rank in ranks if rank is not None)
    reciprocal = sum(1.0 / rank for rank in ranks if rank is not None)
    return {
        "hits": hits,
        "total": total,
        "hit_rate": round(hits / total, 4) if total else 0.0,
        "mrr": round(reciprocal / total, 4) if total else 0.0,
        "questions": results,
    }


def run_evaluation(
    questions_path: Path | str = QUESTIONS_PATH,
    results_path: Path | str | None = RESULTS_PATH,
) -> dict[str, Any]:
    payload = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    questions = payload["questions"]
    top_k = int(payload.get("top_k", 5))
    repo_url = payload["repo_url"]

    def offline_guard(*args, **kwargs):
        raise AssertionError("evaluation must load the pre-built index offline")

    modes: dict[str, Any] = {}
    for mode in ("simple", "code-aware"):
        index, source, _ = get_index(
            repo_url,
            fetch_json=offline_guard,
            fetch_bytes=offline_guard,
            embed_passages=offline_guard,
            index_dir=None,
            mode=mode,
        )
        if source != "prebuilt":
            raise AssertionError(f"expected prebuilt index for {mode}, got {source}")
        modes[mode] = evaluate_mode(index, questions, top_k=top_k)
        modes[mode]["index_source"] = source
        modes[mode]["chunk_count"] = len(index.chunks)

    results = {
        "repo_url": repo_url,
        "repo": payload.get("repo", ""),
        "questions_written_at": payload.get("written_at", ""),
        "run_at": "2026-12-30",
        "retrieval_model": MODEL_NAME,
        "llm_used": False,
        "top_k": top_k,
        "question_count": len(questions),
        "modes": modes,
    }
    if results_path is not None:
        output = Path(results_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(results, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return results


if __name__ == "__main__":
    evaluation = run_evaluation()
    for mode, summary in evaluation["modes"].items():
        print(
            f"{mode}: hits {summary['hits']}/{summary['total']} "
            f"(hit_rate={summary['hit_rate']}, MRR={summary['mrr']})"
        )
        for item in summary["questions"]:
            print(f"  {item['id']}: rank={item['rank']} hit={item['hit']}")
