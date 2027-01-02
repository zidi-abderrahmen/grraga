"""Retrieval-only evaluation against pre-built indexes."""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from .embeddings import MODEL_NAME, embed_query as default_embed_query
from .search import cosine_similarity, get_index, search_index

EVAL_DIR = Path(__file__).resolve().parent / "eval"
QUESTIONS_PATH = EVAL_DIR / "markupsafe_questions.json"
RESULTS_PATH = EVAL_DIR / "markupsafe_results.json"
JAVA_QUESTIONS_PATH = EVAL_DIR / "java_questions.json"
JAVA_RESULTS_PATH = EVAL_DIR / "java_results.json"

_JAVA_MODIFIERS = (
    r"(?:public|protected|private|static|final|abstract|synchronized|native"
    r"|strictfp|default)"
)
_JAVA_TYPE = (
    r"(?!(?:return|throw|new|else|case|assert|yield)\b)"
    r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*(?:\s*<[^()\n]+>)?"
    r"(?:\s*\[\s*\])*"
)
_JAVA_ANNOTATION = r"@[A-Za-z_$][\w$.]*(?:\([^)\n]*\))?"


def _expected_definition(expected: dict[str, Any]) -> str:
    return expected.get("expected_method") or expected.get("expected_function") or ""


def _expected_targets(expected: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (definition, match_name) pairs required for a question."""
    raw_methods = expected.get("expected_methods")
    if isinstance(raw_methods, list) and raw_methods:
        methods = [str(item) for item in raw_methods if isinstance(item, str) and item]
    else:
        single = _expected_definition(expected)
        methods = [single] if single else []
    raw_names = expected.get("match_names")
    names = raw_names if isinstance(raw_names, list) else []
    fallback_name = expected.get("match_name")
    targets: list[tuple[str, str]] = []
    for index, method in enumerate(methods):
        name = ""
        if index < len(names) and isinstance(names[index], str):
            name = names[index]
        elif len(methods) == 1 and isinstance(fallback_name, str):
            name = fallback_name
        if not name:
            name = method.rsplit(".", 1)[-1]
        if name:
            targets.append((method, name))
    return targets


def _java_method_pattern(match_name: str) -> str:
    modifiers = rf"(?:{_JAVA_MODIFIERS}\s+)+"
    type_spec = rf"(?:<[^()\n]+>\s*)?{_JAVA_TYPE}\s+"
    prefix = rf"(?:{modifiers}(?:<[^()\n]+>\s*)?(?:{_JAVA_TYPE}\s+)?|{type_spec})"
    annotations = rf"(?:{_JAVA_ANNOTATION}\s+)*"
    return rf"(?m)^[ \t]*{annotations}{prefix}{re.escape(match_name)}\s*\("


def _matches_target(
    chunk: dict[str, Any],
    expected_file: str,
    definition: str,
    match_name: str,
) -> bool:
    if chunk.get("path") != expected_file:
        return False
    if not match_name:
        return False
    if expected_file.lower().endswith(".java"):
        pattern = _java_method_pattern(match_name)
        return bool(re.search(pattern, chunk.get("text", "")))
    if "." in definition:
        pattern = rf"(?m)^[ \t]+def\s+{re.escape(match_name)}\b"
    else:
        pattern = rf"(?m)^def\s+{re.escape(match_name)}\b"
    return bool(re.search(pattern, chunk.get("text", "")))


def chunk_matches(chunk: dict[str, Any], expected: dict[str, Any]) -> bool:
    """Return True when a chunk defines the expected function/method.

    The same definition check is used for both modes so merged code-aware
    chunks count once for each definition they contain, and split continuations
    without the declaration line do not count in either mode. Legacy
    single-method questions use ``expected_function``/``expected_method``;
    multi-method evaluation resolves each entry from ``expected_methods``.
    """
    if chunk.get("path") != expected["expected_file"]:
        return False
    definition = _expected_definition(expected)
    if definition:
        match_name = expected.get("match_name") or definition.rsplit(".", 1)[-1]
        return _matches_target(
            chunk, expected["expected_file"], definition, str(match_name)
        )
    return any(
        _matches_target(chunk, expected["expected_file"], method, name)
        for method, name in _expected_targets(expected)
    )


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


def _combined_rank(
    ranks: dict[str, int],
    method_names: list[str],
    require_all: bool,
) -> int | None:
    found = [ranks[name] for name in method_names if name in ranks]
    if require_all:
        if not method_names or len(found) != len(method_names):
            return None
        return max(found)
    return min(found) if found else None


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
        expected_file = question["expected_file"]
        targets = _expected_targets(question)
        method_names = [method for method, _name in targets]
        require_all = bool(question.get("require_all_methods", True))
        top: list[dict[str, Any]] = []
        top_method_ranks: dict[str, int] = {}
        for rank, chunk in enumerate(chunks, start=1):
            matched_methods = [
                method
                for method, match_name in targets
                if _matches_target(chunk, expected_file, method, match_name)
            ]
            for method in matched_methods:
                top_method_ranks.setdefault(method, rank)
            top.append(
                {
                    "rank": rank,
                    "path": chunk["path"],
                    "start_line": chunk["start_line"],
                    "end_line": chunk["end_line"],
                    "symbol": chunk.get("symbol", ""),
                    "score": round(float(chunk["score"]), 6),
                    "matches_expected": bool(matched_methods),
                    "matched_methods": matched_methods,
                }
            )
        matched_rank = _combined_rank(top_method_ranks, method_names, require_all)
        full_matches: list[dict[str, Any]] = []
        full_method_ranks: dict[str, int] = {}
        for rank, chunk in enumerate(
            _full_ranking(index, query_vector), start=1
        ):
            matched_methods = [
                method
                for method, match_name in targets
                if _matches_target(chunk, expected_file, method, match_name)
            ]
            if not matched_methods:
                continue
            for method in matched_methods:
                full_method_ranks.setdefault(method, rank)
            full_matches.append(
                {
                    "rank": rank,
                    "path": chunk["path"],
                    "start_line": chunk["start_line"],
                    "end_line": chunk["end_line"],
                    "symbol": chunk.get("symbol", ""),
                    "score": round(float(chunk["score"]), 6),
                    "matched_methods": matched_methods,
                }
            )
        overall_rank = _combined_rank(full_method_ranks, method_names, require_all)
        ranks.append(matched_rank)
        item = {
            "id": question["id"],
            "question": question["question"],
            "expected_file": expected_file,
        }
        if "expected_method" in question:
            item["expected_method"] = question["expected_method"]
        else:
            item["expected_function"] = question["expected_function"]
        if "expected_methods" in question:
            item["expected_methods"] = list(question["expected_methods"])
        if "require_all_methods" in question:
            item["require_all_methods"] = require_all
        item.update(
            {
                "hit": matched_rank is not None,
                "rank": matched_rank,
                "overall_rank": overall_rank,
                "method_ranks": {
                    method: top_method_ranks.get(method)
                    for method in method_names
                },
                "method_overall_ranks": {
                    method: full_method_ranks.get(method)
                    for method in method_names
                },
                "matching_chunks": full_matches,
                "top_5": top,
            }
        )
        results.append(item)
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
    run_at: str | None = None,
) -> dict[str, Any]:
    payload = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    questions = payload["questions"]
    top_k = int(payload.get("top_k", 5))
    repo_url = payload["repo_url"]
    expected_commit = payload.get("commit")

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
        if expected_commit and index.commit != expected_commit:
            raise AssertionError(
                f"expected commit {expected_commit} for {mode}, got {index.commit}"
            )
        modes[mode] = evaluate_mode(index, questions, top_k=top_k)
        modes[mode]["index_source"] = source
        modes[mode]["chunk_count"] = len(index.chunks)

    results = {
        "repo_url": repo_url,
        "repo": payload.get("repo", ""),
        "commit": expected_commit or "",
        "questions_written_at": payload.get("questions_written_at")
        or payload.get("written_at", ""),
        "run_at": run_at or date.today().isoformat(),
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", default=str(QUESTIONS_PATH))
    parser.add_argument("--results", default=str(RESULTS_PATH))
    parser.add_argument("--run-at", default=None)
    args = parser.parse_args()
    evaluation = run_evaluation(args.questions, args.results, run_at=args.run_at)
    for mode, summary in evaluation["modes"].items():
        print(
            f"{mode}: hits {summary['hits']}/{summary['total']} "
            f"(hit_rate={summary['hit_rate']}, MRR={summary['mrr']})"
        )
        for item in summary["questions"]:
            print(f"  {item['id']}: rank={item['rank']} hit={item['hit']}")
