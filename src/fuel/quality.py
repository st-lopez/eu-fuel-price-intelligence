"""Classify parsed observations, reconcile source counts and quarantine rejects.

Day 2 is local-only: no database writes and no official-history adapter yet.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile

from fuel.normalise import NormalisedPrice, OutOfScopeError, ValidationError, normalise
from fuel.parse import ParsedWorkbook, PriceCandidate, parse_workbook


@dataclass(frozen=True)
class RejectedCandidate:
    reason: str
    detail: str
    source_sheet: str
    source_cell: str
    source_hash: str
    raw_date: object
    raw_country: object
    raw_product: object
    raw_unit: object
    raw_price: object


@dataclass(frozen=True)
class QualityResult:
    accepted: tuple[NormalisedPrice, ...]
    rejected: tuple[RejectedCandidate, ...]
    out_of_scope: int
    blank_price_cells: int
    candidate_cells: int
    observation_rows: int
    source_hash: str

    def counts(self) -> dict:
        return {
            "candidate_cells": self.candidate_cells,
            "accepted": len(self.accepted),
            "rejected": len(self.rejected),
            "out_of_scope": self.out_of_scope,
            "blank_price_cells": self.blank_price_cells,
            "observation_rows": self.observation_rows,
            "source_hash": self.source_hash,
            "reconciled": self.candidate_cells == (
                len(self.accepted) + len(self.rejected) + self.out_of_scope
            ),
        }


def _rejected(candidate: PriceCandidate, reason: str, detail: str) -> RejectedCandidate:
    return RejectedCandidate(
        reason=reason, detail=detail, source_sheet=candidate.source_sheet,
        source_cell=candidate.source_cell, source_hash=candidate.source_hash,
        raw_date=candidate.observation_date_raw,
        raw_country=candidate.country_raw, raw_product=candidate.product_raw,
        raw_unit=candidate.unit_raw, raw_price=candidate.price_raw,
    )


def classify(parsed: ParsedWorkbook) -> QualityResult:
    """Every nonblank candidate becomes accepted/rejected/out-of-scope exactly once."""
    accepted = []
    rejected = []
    out_of_scope = 0
    seen: set[tuple] = set()
    for candidate in parsed.candidates:
        try:
            observation = normalise(candidate)
            if observation.key in seen:
                rejected.append(_rejected(candidate, "duplicate_key", "Duplicate key within source workbook"))
                continue
            seen.add(observation.key)
            accepted.append(observation)
        except OutOfScopeError:
            out_of_scope += 1
        except ValidationError as exc:
            rejected.append(_rejected(candidate, exc.reason, str(exc)))
    result = QualityResult(tuple(accepted), tuple(rejected), out_of_scope,
                           parsed.blank_price_cells, parsed.candidate_cells,
                           parsed.observation_rows, parsed.source_hash)
    if not result.counts()["reconciled"]:
        raise AssertionError("Candidate classifications do not reconcile")
    return result


def write_quarantine(path: Path, rejected: tuple[RejectedCandidate, ...]) -> None:
    """Atomically replace newline-delimited JSON; no partial output on failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                          prefix=".quarantine-", suffix=".jsonl",
                                          dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            for item in rejected:
                stream.write(json.dumps(asdict(item), default=str, ensure_ascii=False) + "\n")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--profile", choices=["synthetic", "official"], required=True)
    parser.add_argument("--rejects", type=Path, default=None,
                        help="Optional local JSONL output; should be inside ignored data/")
    args = parser.parse_args()
    try:
        result = classify(parse_workbook(args.workbook, profile=args.profile))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Validation failed: {exc}\n")
    if args.rejects is not None:
        write_quarantine(args.rejects, result.rejected)
    print(json.dumps(result.counts(), indent=2))


if __name__ == "__main__":
    main()
