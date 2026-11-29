"""End-to-end synthetic parsing -> normalisation -> quarantine reconciliation."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

import pytest
from fuel.normalise import normalise
from fuel.parse import ParsedWorkbook, parse_synthetic_workbook
from fuel.quality import classify, write_quarantine

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "synthetic_prices.xlsx"
EXPECTED = json.loads((FIXTURE.parent / "expected.json").read_text(encoding="utf-8"))


def test_reconcile_fixture_and_expected_known_prices():
    result = classify(parse_synthetic_workbook(FIXTURE))
    counts = result.counts()
    for name in ("candidate_cells", "accepted", "rejected", "out_of_scope", "blank_price_cells"):
        assert counts[name] == EXPECTED[name]
    assert counts["reconciled"] is True
    by_key = {r.key: r for r in result.accepted}
    with_tax = by_key[(date(2024, 1, 1), "IE", "PETROL_95", "WITH_TAX")]
    without_tax = by_key[(date(2024, 1, 1), "IE", "PETROL_95", "WITHOUT_TAX")]
    assert with_tax.price_eur_per_litre == Decimal(EXPECTED["examples"]["IE_petrol_with_tax_2024-01-01"])
    assert without_tax.price_eur_per_litre == Decimal(EXPECTED["examples"]["IE_petrol_without_tax_2024-01-01"])
    assert with_tax.price_eur_per_litre - without_tax.price_eur_per_litre == Decimal("0.800")


def test_all_expected_reject_reasons_and_cell_provenance():
    result = classify(parse_synthetic_workbook(FIXTURE))
    assert {r.reason for r in result.rejected} == {"unknown_country", "invalid_price", "invalid_date"}
    assert {(r.source_sheet, r.source_cell) for r in result.rejected} == {
        ("Synthetic with tax", "F5"),
        ("Synthetic with tax", "C6"),
        ("Synthetic with tax", "B7"),
        ("Synthetic with tax", "B8"),
        ("Synthetic with tax", "C8"),
    }
    assert all(len(r.source_hash) == 64 and r.detail for r in result.rejected)


def test_duplicate_natural_key_is_quarantined_without_losing_accounting():
    parsed = parse_synthetic_workbook(FIXTURE)
    repeated = replace(parsed.candidates[0], source_cell="F99", price_raw=999)
    modified = replace(parsed, candidates=parsed.candidates + (repeated,))
    result = classify(modified)
    assert result.counts()["reconciled"]
    assert len(result.accepted) == 8
    assert len(result.rejected) == 6
    assert result.rejected[-1].reason == "duplicate_key"
    assert result.rejected[-1].raw_price == 999


def test_write_jsonl_quarantine_is_atomic_and_repeatable(tmp_path):
    result = classify(parse_synthetic_workbook(FIXTURE))
    target = tmp_path / "quarantine" / "rejects.jsonl"
    write_quarantine(target, result.rejected)
    first = target.read_bytes()
    records = [json.loads(line) for line in target.read_text().splitlines()]
    assert len(records) == 5
    assert records[0]["source_cell"] == "F5"
    write_quarantine(target, result.rejected)
    assert target.read_bytes() == first
    assert not list(target.parent.glob(".quarantine-*"))


def test_full_cli_on_fixture_outputs_counts_and_quarantine(tmp_path):
    target = tmp_path / "rejects.jsonl"
    run = subprocess.run([
        sys.executable, "-m", "fuel.quality", str(FIXTURE),
        "--profile", "synthetic", "--rejects", str(target),
    ], cwd=ROOT, env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")},
       capture_output=True, text=True, check=True)
    result = json.loads(run.stdout)
    assert result["accepted"] == 8 and result["rejected"] == 5
    assert result["reconciled"] is True
    assert len(target.read_text().splitlines()) == 5


def test_real_workbook_adapter_must_not_be_assumed_compatible(tmp_path):
    run = subprocess.run([
        sys.executable, "-m", "fuel.quality", str(FIXTURE),
        "--profile", "official", "--rejects", str(tmp_path / "rejects.jsonl"),
    ], cwd=ROOT, env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")},
       capture_output=True, text=True)
    assert run.returncode != 0
    assert "not verified" in run.stderr
    assert not (tmp_path / "rejects.jsonl").exists()
