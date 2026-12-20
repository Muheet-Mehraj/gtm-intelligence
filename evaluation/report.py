"""Summarize recorded runs locally. No additional model calls."""
import json
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.memory.vector_store import VectorStore, companies


def summarize(rows):
    valid = [r for r in rows if not r["cache_hit"]]
    planners = [r for r in valid if r["planner_ok"] is not None]
    critics = [r for r in valid if r["critic_ok"] is not None]
    false_pass = sum(not r["critic_ok"] and r["attempts"][0]["verdict"] == "PASS" for r in critics)
    failed = sum(r["attempts"][0]["verdict"] == "FAIL" for r in critics)
    wrong = sum(not r["critic_ok"] for r in critics)
    positives = sum(r["target"] in r["attempts"][0]["candidates"] for r in critics)
    with TemporaryDirectory() as directory:
        store = VectorStore(companies(), directory)
        # Diagnostic only. Production retrieval overlaps planning and uses the original query.
        top = []
        for r in planners:
            keywords = r["attempts"][0]["filters"]["keywords"]
            ranked = store.search(" ".join(keywords), 1)
            top.append(bool(ranked and ranked[0]["ticker"] == r["target"]))
    return dict(queries=len(rows), uncached=len(valid),
                planner_runs=len(planners), planner_keyword_top1=sum(top),
                planner_term_and_region=sum(r["planner_ok"] for r in planners),
                critic_runs=len(critics), critic_correct=len(critics)-wrong,
                positive_batches=positives, negative_batches=len(critics)-positives,
                false_pass=false_pass, false_retry=wrong-false_pass-failed, failed=failed,
                final_top1=sum(r["target"] in r["returned"][:1] for r in rows),
                tokens=sum(r["tokens"] for r in valid),
                median_tokens=statistics.median(r["tokens"] for r in valid) if valid else None,
                median_seconds=statistics.median(r["seconds"] for r in valid) if valid else None,
                max_seconds=max((r["seconds"] for r in valid), default=None))


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    cases = json.loads(Path(__file__).with_name("queries.json").read_text())
    if [(r["query"], r["target"]) for r in rows] != [(c["query"], c["ticker"]) for c in cases]:
        raise SystemExit("Runs do not cover all labeled cases in order")
    print(json.dumps(summarize(rows), indent=2))
