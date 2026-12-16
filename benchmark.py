"""Synthetic evaluation. Each column is a separate report of the same incident."""

import csv
import itertools
import json
import statistics
import time

from model import classify, match


def samples():
    with open("samples.csv", encoding="utf8") as f:
        for row in csv.DictReader(f):
            i = int(row["incident"])
            for j, lang in enumerate(["en", "hi", "mr"]):
                yield (
                    dict(
                        text=row[lang],
                        lang=lang,
                        lat=18.52 + j * 0.0002,
                        lon=73.85 + ((i - 1) % 9 // 3) * 0.005,
                        sample=True,
                    ),
                    i,
                    row,
                )


def evaluate(baseline):
    rows = list(samples())
    timings = []
    for _ in range(51):
        start = time.perf_counter_ns()
        predictions = [x | classify(x["text"], baseline) for x, _, _ in rows]
        pairs = [
            (rows[a][1] == rows[b][1], match(predictions[a], predictions[b]) >= 0.85)
            for a, b in itertools.combinations(range(len(rows)), 2)
        ]
        timings.append((time.perf_counter_ns() - start) / 1e6 / len(rows))
    tp = sum(real and pred for real, pred in pairs)
    fp = sum(not real and pred for real, pred in pairs)
    fn = sum(real and not pred for real, pred in pairs)
    result = {}
    for lang in ("en", "hi", "mr"):
        group = [(p, r) for p, (x, _, r) in zip(predictions, rows) if x["lang"] == lang]
        result[lang] = {
            k: sum(p[k] == r[k] for p, r in group) for k in ["category", "urgency"]
        }
        result[lang]["missed_high"] = sum(
            p["urgency"] != "High" and r["urgency"] == "High" for p, r in group
        )
    return dict(
        correct_of_12=result,
        pairs=len(pairs),
        tp=tp,
        fp=fp,
        fn=fn,
        precision=round(tp / (tp + fp), 4) if tp + fp else None,
        recall=round(tp / (tp + fn), 4),
        median_ms_per_report=round(statistics.median(timings[1:]), 4),
    )


if __name__ == "__main__":
    print(json.dumps({"local": evaluate(False), "keyword": evaluate(True)}, indent=2))
