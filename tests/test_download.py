"""Offline HTTP tests with a real synthetic XLSX payload."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest
from fuel.download import DEFAULT_URL, DownloadError, download_workbook, sha256_file

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_prices.xlsx"


class FakeResponse(BytesIO):
    def __init__(self, content: bytes, link: str = DEFAULT_URL):
        super().__init__(content)
        self.link = link

    def geturl(self):
        return self.link


def test_file_hash_and_repeat_safe(tmp_path):
    data = FIXTURE.read_bytes()
    dest = tmp_path / "history.xlsx"
    opener = lambda request, timeout: FakeResponse(data)
    first = download_workbook(dest, opener=opener, sleeper=lambda _: None)
    second = download_workbook(dest, opener=opener, sleeper=lambda _: None)
    assert first.changed is True and second.changed is False
    assert first.sha256 == second.sha256 == sha256_file(FIXTURE)
    assert dest.read_bytes() == data
    assert not list(tmp_path.glob(".fuel-*"))


def test_transient_http_failure_retries(tmp_path):
    calls = []
    waits = []

    def opener(request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise HTTPError(DEFAULT_URL, 503, "unavailable", {}, None)
        return FakeResponse(FIXTURE.read_bytes())

    result = download_workbook(tmp_path / "history.xlsx", opener=opener,
                               sleeper=waits.append, backoff_seconds=0.25)
    assert result.attempts == 2
    assert waits == [0.25]
    assert len(calls) == 2


def test_404_does_not_retry_or_remove_existing_file(tmp_path):
    dest = tmp_path / "history.xlsx"
    dest.write_bytes(FIXTURE.read_bytes())
    calls = []

    def opener(request, timeout):
        calls.append(1)
        raise HTTPError(DEFAULT_URL, 404, "missing", {}, None)

    with pytest.raises(DownloadError, match="HTTP 404"):
        download_workbook(dest, opener=opener, sleeper=lambda _: None)
    assert calls == [1]
    assert dest.read_bytes() == FIXTURE.read_bytes()


def test_network_timeout_exhausts_retries(tmp_path):
    calls = []

    def opener(request, timeout):
        calls.append(1)
        raise URLError("timeout")

    with pytest.raises(DownloadError, match="after 2 attempt"):
        download_workbook(tmp_path / "history.xlsx", attempts=2,
                          opener=opener, sleeper=lambda _: None)
    assert len(calls) == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("payload", [b"not a workbook", b"PK\\x03\\x04broken"])
def test_invalid_payload_preserves_previous_file(tmp_path, payload):
    dest = tmp_path / "history.xlsx"
    dest.write_bytes(FIXTURE.read_bytes())
    with pytest.raises(DownloadError):
        download_workbook(dest, opener=lambda request, timeout: FakeResponse(payload),
                          sleeper=lambda _: None)
    assert dest.read_bytes() == FIXTURE.read_bytes()
    assert not list(tmp_path.glob(".fuel-*"))


def test_reject_unapproved_domain_or_redirect(tmp_path):
    with pytest.raises(ValueError, match="HTTPS Commission"):
        download_workbook(tmp_path / "history.xlsx", url="https://example.com/f.xlsx")
    with pytest.raises(DownloadError, match="redirected"):
        download_workbook(tmp_path / "history.xlsx",
                          opener=lambda request, timeout: FakeResponse(
                              FIXTURE.read_bytes(), "https://example.com/steal"))
    assert not (tmp_path / "history.xlsx").exists()


def test_size_limit_and_no_temp_leftovers(tmp_path, monkeypatch):
    import fuel.download as module
    monkeypatch.setattr(module, "MAX_BYTES", 100)
    with pytest.raises(DownloadError, match="25 MiB"):
        download_workbook(tmp_path / "history.xlsx",
                          opener=lambda request, timeout: FakeResponse(FIXTURE.read_bytes()))
    assert not list(tmp_path.glob(".fuel-*"))
