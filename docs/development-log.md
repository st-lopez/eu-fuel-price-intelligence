# Development log

## Day 1 — foundation (generated, pending user approval)

- P01-D01-C1: scope, architecture and source permissions documented. No remote repository inspected or modified; initial repository assumption.
- Source page and Commission reuse policy verified; live binary retrieval failed (DNS). Actual schema remains a Day 2 gate.
- Next: pin environment, add synthetic fixture and smoke tests.
- P01-D01-C2: version-pinned Python environment, ignore rules and placeholder local configuration; Airflow/PostgreSQL deferred.
- P01-D01-C3: synthetic XLSX, generator, expected counts, canonical contract and bounded local inspection script. Actual sheet mapping deliberately deferred.

- P01-D01-C4: package and six baseline smoke cases. Python 3.13.5 on Linux; isolated venv populated from exact preinstalled distributions (network unavailable, not a fresh PyPI installation). `pip check` passed; `pytest -q` 6 passed; ignore checks passed. Windows installation and actual source parsing not verified.
- Day 1 generated/tested locally; no user GitHub commits confirmed. Next: confirm real workbook layout and implement download, parsing, normalisation, quarantine.
