# Three-minute walkthrough

Start with a fresh disposable stack and run `docker compose exec web python demo.py` once. Every generated record carries the Sample flag. Running again creates additional cases.

1. **Intake** — Sign in as `demo-reporter` with REPORTER_TOKEN. Filter by मराठी and open the report about the overflowing school entrance. Show its priority and status. Reporters cannot decide a case.
2. **Compare** — Sign out and use `demo-reviewer` with REVIEWER_TOKEN. Open the Hindi pipe report (#10 on a clean run). Compare it with the English report near the library. Inspect the coordinates and audit history. Confirm the duplicate only after comparing both.
3. **Decide** — Open the high-priority wire incident (#11). Check the category and urgency, then choose Assign. Open it again and choose Resolve to simulate completed work.
4. **Inspect** — Sign in as `demo-auditor` with AUDITOR_TOKEN and open #11. Expand Audit history to follow the queue, worker and reviewer events. The auditor cannot submit or change reports.
5. **Challenge** — Run `docker compose exec web python benchmark.py`. Explain the missed ambulance case and why reviewers should verify priority even when category confidence is high.

For a low-confidence example submit “Something unusual near the square” with English, latitude 18.50, longitude 73.80 and Sample selected. Refresh after processing and inspect the Review queue.

## Map and citizen receipt

Use **Map view** to compare nearby reports. Open a grouped pin to choose a case. To try intake, select **New complaint**. Choose **Use my location** on localhost or HTTPS, or enter sample coordinates. Mark the report as sample data. Attach a nonsensitive JPEG or PNG under 5 MiB. Submit and copy the returned tracking code.

Sign out and choose **Track complaint**. Paste the code. Check that the public result contains no report text, image, location, actor, or internal ID. The direct tracking link is `/#track`.

For an automated browser pass, install the Playwright Python package and Chromium on a test machine. Set BASE_URL to a seeded disposable demo and REVIEWER_TOKEN to its demo key. Run `python browser_check.py`. CHROMIUM defaults to /usr/bin/chromium. The script creates a sample report and uploads a screenshot.
