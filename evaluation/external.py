"""Company identification only. Do not send third-party questions to an LLM."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.memory.vector_store import VectorStore, companies

REV = 'cc39aeb4afdf33909ee1412188bf89035950c2eb'
URL = f"https://raw.githubusercontent.com/patronus-ai/financebench/{REV}/data/financebench_open_source.jsonl"
# First question per distinct in-directory issuer in source order.
TARGETS = dict(zip("03029 04735 06655 03882 03069 00476 05718 02608 04660 10285 03473 10130 04209 05915 04103 00956 00299 10499 04412 04171".split(),
                   "MMM ADBE AMZN AMCR AMD AXP AWK BBY XYZ BA KO GLW COST CVS GIS JNJ JPM KHC LMT MGM".split(), strict=True))


def evaluate(path):
    questions = {r['financebench_id']: r['question'] for r in
                 map(json.loads, Path(path).read_text(encoding="utf-8").splitlines())}
    with TemporaryDirectory() as directory:
        store = VectorStore(companies(), directory)
        runs = []
        for number, ticker in TARGETS.items():
            key = 'financebench_id_' + number
            results = [r['ticker'] for r in store.search(questions[key])]
            runs.append(dict(id=key, expected=ticker, results=results))
        return dict(n=len(runs), top1=sum(r["expected"] in r["results"][:1] for r in runs),
                    top5=sum(r["expected"] in r["results"] for r in runs),
                    empty=sum(not r["results"] for r in runs), runs=runs)


if __name__ == "__main__":
    import sys
    print(json.dumps(evaluate(sys.argv[1]), indent=2))
