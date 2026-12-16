# Three-minute walkthrough

Start with a fresh disposable stack and run `docker compose exec web python demo.py` once. Every generated record carries the Sample flag. Running again creates additional cases.

1. **Intake** — Sign in with REPORTER_TOKEN. Filter by मराठी and open the report about the overflowing school entrance. Show its priority and status. Reporters cannot decide a case.
2. **Compare** — Sign out and use REVIEWER_TOKEN. Open the Hindi pipe report (#10 on a clean run). Compare it with the English report near the library. Inspect the coordinates and audit history. Confirm the duplicate only after comparing both.
3. **Decide** — Open the high-priority wire incident (#11). Check the category and urgency, then choose Assign. Open it again and choose Resolve to simulate completed work.
4. **Inspect** — Sign in with AUDITOR_TOKEN and open #11. Expand Audit history to follow the queue, worker and reviewer events. The auditor cannot submit or change reports.
5. **Challenge** — Run `docker compose exec web python benchmark.py`. Explain the missed ambulance case and why reviewers should verify priority even when category confidence is high.

For a low-confidence example submit “Something unusual near the square” with English, latitude 18.50, longitude 73.80 and Sample selected. Refresh after processing and inspect the Review queue.
