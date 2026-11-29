# Development log

## Day 1 — foundation (generated, pending user approval)

- P01-D01-C1: scope, architecture and source permissions documented. No remote repository inspected or modified; initial repository assumption.
- Source page and Commission reuse policy verified; live binary retrieval failed (DNS). Actual schema remains a Day 2 gate.
- Next: pin environment, add synthetic fixture and smoke tests.
- P01-D01-C2: version-pinned Python environment, ignore rules and placeholder local configuration; Airflow/PostgreSQL deferred.
- P01-D01-C3: synthetic XLSX, generator, expected counts, canonical contract and bounded local inspection script. Actual sheet mapping deliberately deferred.

- P01-D01-C4: package and six baseline smoke cases. Python 3.13.5 on Linux; isolated venv populated from exact preinstalled distributions (network unavailable, not a fresh PyPI installation). `pip check` passed; `pytest -q` 6 passed; ignore checks passed. Windows installation and actual source parsing not verified.
- Day 1 generated/tested locally; no user GitHub commits confirmed. Next: confirm real workbook layout and implement download, parsing, normalisation, quarantine.

## Day 2 — development batch (generated; user has not confirmed applying commits)

- User reported six local Day 1 commits and later a push; remote current state has not been independently inspected. Day 2 patches target **Day 1 final-tree contents**, not commit SHAs; check patch compatibility before applying.
- P01-D02-C1: approved-source HTTPS downloader with retryable HTTP errors, network retries, streaming cap, SHA-256, ZIP checks and atomic replace. No external download successfully executed in build environment. Offline fake-HTTP tests only.
- Dependency decision: Python stdlib `urllib` and `hashlib`, avoiding new packages and any paid service.
- P01-D02-C2: read-only XLSX parsing of the *verified synthetic layout only*, retaining provenance, native date types, original units and all nonblank candidates; reject unknown workbook layouts rather than guessing.
- P01-D02-C3: explicit mappings for EU27 country codes plus a historical GB alias, two MVP fuel products, two volume-price units; Decimal conversion, strict calendar dates and stable canonical keys. Actual historical country coverage remains unverified.
- P01-D02-C4: classify every nonblank candidate, fail closed on unknown types, output atomic JSONL quarantine, reconcile synthetic counts (14 = 8 + 5 + 1), test duplicate business keys and exercise fixture CLI. No persistence/upsert/DAG yet.
- Live EC workbook source verification: official page and downloadable URL found; attempt to fetch workbook bytes from build environment failed due network restrictions. Cannot verify source sheets or run live parser; `--profile official` deliberately errors until verified. Correctness gate carried forward, not silently considered complete.
- Tests run in Linux Python 3.13.5 with pinned packages already installed in environment. See packaged validation evidence. Windows test and user's remote Git state not independently verified.
