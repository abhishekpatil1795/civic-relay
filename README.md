<div align="center">

# Civic Relay

**One complaint desk for English · हिन्दी · मराठी**

[![Verify](https://github.com/abhishekpatil1795/civic-relay/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/abhishekpatil1795/civic-relay/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-263554?style=flat-square&logo=python)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-087965?style=flat-square&logo=fastapi)](/api.py)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-315580?style=flat-square&logo=postgresql)
![Redis](https://img.shields.io/badge/Redis-7-b42336?style=flat-square&logo=redis)
![Model](https://img.shields.io/badge/Inference-local-5145cd?style=flat-square)

[Quick start](#quick-start) · [Results](#measured-results) · [Deployment](docs/deploy.md) · [Demo walkthrough](docs/demo.md)

</div>

[Staff sign-in and citizen tracking](docs/entry.png) · [Mobile queue](docs/mobile.png) · [Map, photo and receipt walkthrough](docs/demo.md#map-and-citizen-receipt)

![Reviewer dashboard showing twelve synthetic complaints in three languages](docs/dashboard.png)

A resident reports a leaking pipe in English. Another reports the same leak in Hindi 22 metres away. Civic Relay places their reports side by side so a reviewer can confirm the match, correct the priority, or assign separate cases.

> **Demonstration system.** All included reports and coordinates are synthetic. Keep a person responsible for urgent intake. The current rules miss some emergencies.

## Quick start

Use Docker Compose v2 and OpenSSL. No external model service or API key is required.

```sh
sh setup.sh
docker compose build web
docker compose up -d --wait --no-build
curl -fsS --retry 8 --retry-connrefused http://localhost:3000/health
docker compose exec web python demo.py
```

Open [the dashboard](http://localhost:3000) and sign in as `demo-reviewer` with the value of `REVIEWER_TOKEN` from your private `.env`. Use [Swagger UI](http://localhost:3000/docs) for the HTTP API. The setup script creates random secrets and refuses to overwrite an existing file.

| Staff role | Submit | Track all cases | See audit history | Decide |
|---|:---:|:---:|:---:|:---:|
| Reporter | ✓ | ✓ | | |
| Reviewer | ✓ | ✓ | ✓ | ✓ |
| Auditor | | ✓ | ✓ | |

These are internal staff roles. Configure individual accounts using the [staff identity guide](docs/deploy.md#staff-identity). Citizens use Track complaint with a private receipt code, without a staff account. Tokens stay in browser memory until reload. Every role can read descriptions and coordinates.

## Measured results

**[Blind comparison on 90 independently written synthetic reports](evaluation/README.md)** · MiniLM 70.0% versus character prototypes 58.9% category accuracy. Both missed 20 of 36 urgent cases. Keep human review in place for every incoming report.

### Original demonstration fixture

[36 synthetic reports](samples.csv) cover 12 incidents, each written in three languages. Each language has five high-urgency reports. Scores include every prediction before review.

| Language | Local category | Keyword category | Local urgency | Keyword urgency |
|---|---:|---:|---:|---:|
| English | 91.7% (11/12) | 16.7% (2/12) | 91.7% (11/12) | 58.3% (7/12) |
| हिन्दी | 100% (12/12) | 50.0% (6/12) | 91.7% (11/12) | 58.3% (7/12) |
| मराठी | 100% (12/12) | 41.7% (5/12) | 91.7% (11/12) | 58.3% (7/12) |

| Method | Duplicate precision | Recall | TP / FP / FN | Median compute per report |
|---|---:|---:|---:|---:|
| Local | 69.4% | 94.4% | 34 / 15 / 2 | 1.6306 ms |
| Keywords | 35.0% | 19.4% | 7 / 13 / 29 | 0.0496 ms |

**Where it fails.** The ambulance stuck in a pothole was marked Routine in all three languages. Separate leaks in the same vicinity can score as duplicates. The keyword baseline missed every urgent report because none used its explicit urgency terms. Better recall costs more CPU time and still leaves 15 false positives.

**Method.** [benchmark.py](benchmark.py) compares all 630 unordered pairs, including 36 positives with the same incident ID. Each method uses the same 150 m cutoff. The baseline picks the first matching category keyword, checks four explicit urgency cues, and compares shared category flags. The local method uses nine incident dimensions and a broader urgency vocabulary. Both require a score ≥ 0.85. Precision is TP/(TP+FP) and recall is TP/(TP+FN). Timing divides the median of 50 warm batch runs by 36, including all pair comparisons and excluding storage and HTTP. The benchmark evaluates pair scoring independently of the worker’s single best suggestion.

**End-to-end load.** On a shared Linux Docker host with one worker, six concurrent clients finished 36/36 submissions at 1.4 reports/s. Median time from submission to observed triage was 3.58 s and p95 was 6.82 s. This includes queueing, HTTP, database work and polling every 100 ms. Host contention and existing cases affect results.

[Raw comparison](docs/results.json) · [Load run](docs/load.json) · [Model source](model.py)

```sh
docker compose exec web python -m pytest -q -p no:cacheprovider
docker compose exec web python benchmark.py
# Writes 36 sample records. Use a disposable deployment.
docker compose exec web python load.py
```

## Architecture

```mermaid
flowchart LR
    Desk[Staff dashboard] --> API[FastAPI]
    API -->|Complaint + event| DB[(PostgreSQL)]
    API -->|Wake signal| R[(Redis)]
    R --> W[Worker]
    W -->|Claim and commit| DB
    W --> M[Local classifier]
    M --> D[Nearby matches]
    D --> W
    DB -->|Status + audit| API
```

1. **Intake.** FastAPI validates the language, text and coordinates. A transaction records the queued case and event before the API signals Redis and returns 202. A periodic database check recovers missed signals.
2. **Classification.** The worker compares normalized character 3–5 grams against hand-authored multilingual prototypes. Squared similarity to each incident type forms a unit-length embedding when there is overlap. The leading dimension selects the category. Urgency uses separate multilingual rules. No training or network call occurs.
3. **Matching.** The worker checks up to 500 active reports from the previous seven days in a latitude band. It separates sample and real data, then applies Haversine distance and cosine similarity. A PostgreSQL transaction lock serializes worker decisions to reduce missed matches during concurrent intake.
4. **Review.** High urgency, a candidate match or a confidence score below 0.55 sends the report to Review. Confidence combines strength and the margin between the top two incident scores. A reviewer can confirm a duplicate or assign the case. Assigned cases can be resolved. After three processing failures a reviewer can manually classify the failed case. Every state transition writes an event in the same transaction.

## Trade-offs and limits

- The sample set and prototypes share vocabulary and authorship. Twelve reports per language cannot establish field accuracy. Validate on independently labeled local reports before deployment, particularly code-switching, negation, transliteration and uncommon emergencies.
- The confidence score is a heuristic, not a probability. Location accuracy, sparse vocabulary and the candidate cap can change results. Assigned means routed to a category. There is no external municipal dispatch integration.
- Serialized inference and one connection per database operation simplify recovery and limit throughput. For higher traffic, measure connection pooling and spatial indexing first.
- Demo credentials identify roles only. Configure STAFF_ACCOUNTS for individual identities. The audit history has no API edit route but database administrators can modify it. Add retention controls, rate limits, backups and independent audit storage before handling personal data.
- The API filters and counts the entire matching queue and returns up to 100 reports per page. The interface is in English. Complaint content supports all three languages.
