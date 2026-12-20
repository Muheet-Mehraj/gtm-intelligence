"""Measure a single sequential pass against the public API. No client-side key."""
import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).parent
ENDPOINT = "https://gtm-intelligence.onrender.com/run"


def probe(case, response):
    first = response["attempts"][0] if response["attempts"] else {}
    planner = first.get("planner", {})
    critic = first.get("critic", {})
    expected = case["ticker"]
    candidates = first.get("candidates", [])
    filters = first.get("filters", {})
    keywords = " ".join(filters.get("keywords", [])).lower().split()
    terms = set(case["query"].lower().split())
    return dict(query=case["query"], target=expected, seconds=response["total_latency_s"],
                tokens=response["tokens"], cache_hit=response["cache_hit"],
                attempts=response["attempts"],
                planner_ok=(bool(terms.intersection(keywords)) and
                            filters.get("region", "").lower() in ("global", "us", "usa"))
                if planner else None,
                critic_ok=((first["verdict"] == "PASS") == (expected in candidates))
                if critic.get("verified") and first["verdict"] in ("PASS", "RETRY") else None,
                returned=[r["ticker"] for r in response["results"]])


def main():
    cases = json.loads((ROOT / "queries.json").read_text())
    with httpx.Client(timeout=100) as client:
        for i, case in enumerate(cases):
            if i:
                time.sleep(3.2)
            response = client.post(ENDPOINT, json={"query": case["query"]})
            response.raise_for_status()
            print(json.dumps(probe(case, response.json())), flush=True)


if __name__ == "__main__":
    main()
