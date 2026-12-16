"""Evaluate both frozen category classifiers against the same blind reports."""

import csv, hashlib, json, time, statistics
from pathlib import Path
import model, semantic

path = Path("evaluation/blind.csv")
assert (
    hashlib.sha256(path.read_bytes()).hexdigest()
    == "79a24ef9122b223e3082f8c34ab2cfb2b0ea9044f15823e221107425ed1c1319"
)
rows = list(csv.DictReader(path.open(encoding="utf8")))
assert len(rows) == len({r["text"] for r in rows}) == 90
report = {}
for name, engine in (("current", model), ("minilm", semantic)):
    start = time.perf_counter()
    engine.classify("warm up")
    report[name] = {"warmup_ms": round(1000 * (time.perf_counter() - start), 2)}
    times = []
    for lang in ("en", "hi", "mr"):
        group = [r for r in rows if r["lang"] == lang]
        assert len(group) == 30
        category = urgency = missed = review = 0
        for row in group:
            start = time.perf_counter()
            p = engine.classify(row["text"])
            times.append((time.perf_counter() - start) * 1000)
            category += p["category"] == row["category"]
            urgency += p["urgency"] == row["urgency"]
            missed += row["urgency"] == "High" and p["urgency"] != "High"
            review += p["confidence"] < 0.55 or p["urgency"] == "High"
        report[name][lang] = dict(
            n=len(group),
            category_correct=category,
            urgency_correct=urgency,
            missed_high=missed,
            review_without_duplicates=review,
        )
    report[name]["median_ms"] = round(statistics.median(times), 3)
print(json.dumps(report, indent=2))
