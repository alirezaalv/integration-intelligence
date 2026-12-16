"""Print Recall@5 / MRR for the labelled retrieval queries in lexical and (if available) hybrid mode."""

from __future__ import annotations

import json
from pathlib import Path

from app.retrieval.embeddings import probe
from app.retrieval.search import search

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    cases = [c for c in json.loads((ROOT / "evaluations/datasets/cases.json").read_text())["cases"] if c["category"] == "retrieval"]
    labels = json.loads((ROOT / "evaluations/expected_results/labels.json").read_text())["labels"]
    modes = ["lexical"] + (["hybrid"] if probe()["available"] else [])
    for mode in modes:
        recalls, rrs = [], []
        print(f"\n== {mode}")
        for c in cases:
            res = search(c["query"], top_k=5, mode=mode)
            ranked = list(dict.fromkeys(r["document_id"] for r in res["results"]))[:5]
            rel = labels[c["id"]]["relevant"]
            recalls.append(sum(d in ranked for d in rel) / len(rel))
            rrs.append(next((1 / (i + 1) for i, d in enumerate(ranked) if d in rel), 0.0))
            print(f"{c['id']:<8} R@5={recalls[-1]:.2f} RR={rrs[-1]:.2f} [{res['retrieval_mode']}] {', '.join(ranked)}")
        print(f"Recall@5={sum(recalls) / len(recalls):.3f}  MRR={sum(rrs) / len(rrs):.3f}  (n={len(cases)})")


if __name__ == "__main__":
    main()
