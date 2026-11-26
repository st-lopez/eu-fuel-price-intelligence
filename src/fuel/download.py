"""Bounded, retrying and atomic public EU workbook downloader.

HTTP transfers are deliberately synchronous and local-only. This module does not
run on import and never accesses a paid API.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

# Identified from the Commission's public Weekly Oil Bulletin download link.
DEFAULT_URL = (
    "https://energy.ec.europa.eu/document/download/"
    "906e60ca-8b6a-44e7-8589-652854d2fd3f_en"
    "?filename=Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx"
)
MAX_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 250 * 1024 * 1024
TRANSIENT_HTTP_CODES = frozenset({429, 500, 502, 503, 504})


class DownloadError(RuntimeError):
    """Rejected or unsuccessful workbook download."""


@dataclass(frozen=True)
class DownloadResult:
    path: str
    sha256: str
    size_bytes: int
    changed: bool
    attempts: int
    url: str


def _approved_url(url: str) -> bool:
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.hostname == "energy.ec.europa.eu"
            and parsed.port in (None, 443) and parsed.username is None
            and parsed.password is None and parsed.path.startswith("/document/download/"))


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _check_workbook(path: Path) -> None:
    """Check XLSX ZIP structure and bounded declared uncompressed length."""
    try:
        with ZipFile(path) as archive:
            names = set(archive.namelist())
            if not {"[Content_Types].xml", "xl/workbook.xml"} <= names:
                raise DownloadError("Response is not an XLSX workbook")
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise DownloadError("Uncompressed XLSX exceeds safety limit")
            if any(item.flag_bits & 0x1 for item in archive.infolist()):
                raise DownloadError("Encrypted ZIP member is not supported")
    except BadZipFile as exc:
        raise DownloadError("Response is not a valid ZIP/XLSX") from exc


def download_workbook(
    destination: Path,
    url: str = DEFAULT_URL,
    *,
    attempts: int = 3,
    timeout_seconds: float = 20,
    backoff_seconds: float = 0.5,
    opener: Callable = urlopen,
    sleeper: Callable[[float], None] = time.sleep,
) -> DownloadResult:
    """Download with retries, bounded streaming, checksum and atomic replace.

    Injected opener/sleeper permit full HTTP failure tests with zero network.
    Existing output survives all failed attempts or invalid responses.
    """
    destination = Path(destination)
    if not _approved_url(url):
        raise ValueError("Source must be an HTTPS Commission workbook download")
    if destination.suffix.lower() != ".xlsx":
        raise ValueError("Destination must have .xlsx extension")
    if not 1 <= attempts <= 8 or timeout_seconds <= 0 or backoff_seconds < 0:
        raise ValueError("Invalid retry/timeout/backoff parameters")
    destination.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(1, attempts + 1):
        temporary: Path | None = None
        try:
            request = Request(url, headers={"User-Agent": "EUFuelPriceIntelligence/0.1 (academic open data)"})
            with opener(request, timeout=timeout_seconds) as response:
                resolved_url = response.geturl() if hasattr(response, "geturl") else url
                if not _approved_url(resolved_url):
                    raise DownloadError("Download redirected outside the approved source")
                with tempfile.NamedTemporaryFile(
                    mode="wb", suffix=".xlsx", prefix=".fuel-", dir=destination.parent,
                    delete=False,
                ) as out:
                    temporary = Path(out.name)
                    digest = hashlib.sha256()
                    total = 0
                    while True:
                        part = response.read(64 * 1024)
                        if not part:
                            break
                        total += len(part)
                        if total > MAX_BYTES:
                            raise DownloadError("XLSX download exceeds 25 MiB limit")
                        out.write(part)
                        digest.update(part)
            assert temporary is not None
            _check_workbook(temporary)
            checksum = digest.hexdigest()
            if destination.is_file() and sha256_file(destination) == checksum:
                return DownloadResult(str(destination), checksum, total, False, attempt, url)
            os.replace(temporary, destination)
            temporary = None
            return DownloadResult(str(destination), checksum, total, True, attempt, url)
        except HTTPError as exc:
            if exc.code not in TRANSIENT_HTTP_CODES or attempt == attempts:
                raise DownloadError(f"HTTP {exc.code} after {attempt} attempt(s)") from exc
        except (URLError, TimeoutError, ConnectionError) as exc:
            if attempt == attempts:
                raise DownloadError(f"Network failure after {attempt} attempt(s)") from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        sleeper(backoff_seconds * 2 ** (attempt - 1))
    raise AssertionError("Unreachable retry state")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/history.xlsx"))
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()
    try:
        result = download_workbook(args.output, args.url, attempts=args.attempts)
    except (DownloadError, ValueError) as exc:
        parser.exit(1, f"Download failed: {exc}\n")
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
