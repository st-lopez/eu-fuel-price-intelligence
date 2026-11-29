

## Day 2 — ingestion modules (work in progress)

The Day 2 downloader can obtain the public workbook with bounded retries, a SHA-256 checksum, and atomic local replacement:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m fuel.download --output data/history.xlsx
```

It requires public internet access and does not use paid services. The real workbook adapter **must not be assumed verified** merely because a download succeeds: the current build environment cannot retrieve the binary. Parser validation remains limited to an explicitly documented synthetic profile until the actual workbook is inspected.

### Run synthetic Day 2 ingest/quality checks

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m fuel.quality tests/fixtures/synthetic_prices.xlsx --profile synthetic --rejects data/rejects.jsonl
```

The expected fixture reconciliation is 14 candidates = 8 accepted + 5 rejected + 1 out of scope; 16 missing price cells are counted separately. Rejection rows are saved locally under ignored `data/`. See [Day 2 ingestion contract](docs/day2-ingestion.md). The **official** workbook profile is deliberately unsupported until the real workbook schema is inspected; only the verified synthetic layout parses today. Database storage and orchestration remain future milestones.
