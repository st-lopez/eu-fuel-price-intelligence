# Day 2 — bounded ingestion and validation

**Scope and evidence:** Four local-only modules exist and are tested against a **synthetic** fixture. The downloadable official historical workbook was linked from the [European Commission Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en), but the binary was **not accessible** from the builder environment on 2026-11-25. As a result, the `official` parsing profile intentionally fails closed. Download success does **not** imply the source adapter is verified. No real European Commission price observations have been parsed, validated, stored, or reported by this batch.

## Dependency and cost boundary

Use the Day 1 Python 3.12/3.13 virtual environment, pinned `openpyxl` and `pytest` from `requirements.lock`, plus the Python standard library. New third-party dependencies: **none**. Network use is optional and limited to a public HTTPS workbook URL. No database, cloud service, payment card, Docker, or hosted API required for Day 2.

## Run on Windows PowerShell

From the repository root:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m fuel.quality tests/fixtures/synthetic_prices.xlsx --profile synthetic --rejects data/rejects.jsonl
Get-Content data/rejects.jsonl
```

Expected **synthetic** output: `candidate_cells=14`, `accepted=8`, `rejected=5`, `out_of_scope=1`, `blank_price_cells=16`, `observation_rows=6`, `reconciled=true`. Rejects file contains five JSONL objects with `reason`, `detail`, `source_sheet`, `source_cell`, `source_hash` and original values. `data/` is Git-ignored.

Optional live fetch (only if you want to inspect the public workbook):

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m fuel.download --output data/history.xlsx
.\.venv\Scripts\python.exe scripts/inspect_workbook.py data/history.xlsx --rows 12 --columns 100 > data/schema-preview.json
```

Share the public XLSX or its preview with the project to implement and test an **official** source adapter based on verified worksheet layout before claiming the historical workbook parses. The inspector is bounded to 30 preview rows and 100 columns and may not show every header block: inspect further as needed, then construct a real-workbook sample fixture without publishing raw downloads.

## Data flow (Day 2)

```mermaid
flowchart LR
    A[Public XLSX URL] -->|urllib HTTPS retries| B[Atomic local XLSX + SHA-256]
    C[Verified synthetic XLSX] --> D[Parse cells with source locations]
    D --> E[Explicit country/product/date/unit normalisation]
    E --> F[Accepted Decimal prices]
    E --> G[Quarantined rejects JSONL]
    E --> H[Known out-of-scope count]
    D --> I[Blank cell count]
```

The downloader output is deliberately **not connected to the synthetic parser**: that connection requires a verified real-workbook adapter.

## Engineering design decisions

- Downloader uses bounded streaming (25 MiB), transient-only retries (HTTP 429/500/502/503/504 and network errors), exponential delay, SHA-256, basic XLSX ZIP structure validation, and atomic same-directory replacement. It does not replace a valid existing file on a failed download. Redirect targets are restricted to the same approved Commission host. The default workbook URL is a snapshot of the public site and may change.
- Parser uses `openpyxl` read-only mode and a strict layout profile. It preserves raw types, units and source coordinates. It doesn't drop invalid nonblank cells; it excludes clearly marked synthetic footers. The source provenance hash is computed over workbook bytes.
- Normaliser uses `Decimal`, never guessed mass-to-volume conversion, strict ISO or Excel dates, an explicit small product vocabulary, and a canonical `(date, country, product, tax_basis)` key. The historical UK mapping and EU27 code set are hypotheses for the future official adapter, **not evidence of EC workbook columns**.
- Quarantine separates known out-of-scope products from invalid observations, tracks rejection reasons and preserves source cell references in JSONL. Intra-workbook duplicate keys are rejected instead of silently overwritten. Quarantine JSONL files replace atomically. Database-level idempotent upserts and true source revisions are **Day 3**, not part of this batch.

## Known limitations / gates

- The `official` profile refuses all workbooks; fixture parser is **not** a real EC history parser. Requires one real workbook to map layout, units, dates, historical country coverage, aggregates, formulas and revision semantics. The official page publishes the history download; metadata alone does not verify worksheet structure.
- A `source_hash` identifies file bytes; it is not a cryptographic signature or publisher authentication. Two independently regenerated XLSX files may have different hashes despite identical observations.
- A syntax-valid ZIP is not guaranteed to be a safe XLSX; downloading and parsing untrusted files still has residual security risk.
- Current implementation buffers synthetic candidates and outcomes in memory. Real history may require generator/streaming ingestion and resource limits after schema inspection.
- This batch has no PostgreSQL persistence, Airflow DAG, report or measured database benchmark. Nothing has been pushed to the user's GitHub by the builder.

## Tests and evidence

Run `pytest -q` locally. Unit tests use fake HTTP responses to check network failures, retry rules, redirect blocking, byte size caps, atomic replacement and repeat hashing; fixture integration tests check observed source cells, Decimal unit conversion, dates, quarantine paths, duplicates and reconciliation. These tests verify offline functionality, not production-scale or live-source correctness. The builder validation output is in the Day 2 ZIP, and a fresh Windows/PyPI installation needs local confirmation.
