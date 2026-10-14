"""What the Anthropic API calls actually cost, from logs/api_usage.jsonl.

Every SdkBackend call appends its token counts there (src/boydclips/llm.py).
Prices are first-party API rates per million tokens (claude-api skill, cached
2026-10-06); cache writes are billed at 1.25x input, cache reads at the listed rate.

    python tools/api_cost.py            # all time, by day and by model
    python tools/api_cost.py --since 2026-10-10
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "logs" / "api_usage.jsonl"

# model: (input, output, cache_read) in $ per million tokens
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}


def cost(row: dict) -> float:
    inp, out, read = PRICES.get(row["model"], PRICES["claude-opus-5-5"])
    return (row["input"] * inp + row["cache_write"] * inp * 1.25
            + row["cache_read"] * read + row["output"] * out) / 1e6


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="")
    a = ap.parse_args()
    if not LOG.exists():
        print("no API calls logged yet")
        return 0
    by_day: dict[str, float] = defaultdict(float)
    by_model: dict[str, list] = defaultdict(lambda: [0, 0.0])
    for line in LOG.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["ts"] < a.since:
            continue
        c = cost(row)
        by_day[row["ts"][:10]] += c
        by_model[row["model"]][0] += 1
        by_model[row["model"]][1] += c
    for day, c in sorted(by_day.items()):
        print(f"{day}  ${c:8.2f}")
    for model, (n, c) in sorted(by_model.items()):
        print(f"{model:20s} {n:6d} calls  ${c:8.2f}  (${c / n:.4f}/call)")
    print(f"TOTAL ${sum(by_day.values()):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
