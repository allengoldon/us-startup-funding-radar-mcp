"""Unit tests for SSRF protection, rate limiting, User-Agent hygiene, and HTTP retry logic."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any, List

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.fetcher import (
    DEFAULT_USER_AGENT,
    FetchError,
    SSRFBlockedError,
    SafeHttpFetcher,
    sanitize_sec_user_agent,
    validate_public_https_url,
)


def _public_dns(_host: str, _port: int) -> List[str]:
    return ["23.215.104.10"]


class _FakeResponse(io.BytesIO):
    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self.close()
        return False


class TestFetcherSSRF(unittest.TestCase):
    def test_blocks_non_https_ip_literals_creds_and_non_allowlisted_hosts(self) -> None:
        bad_urls = [
            "",
            "http://efts.sec.gov/LATEST/search-index",
            "file:///etc/passwd",
            "https://user:pass@efts.sec.gov/LATEST/search-index",
            "https://127.0.0.1/admin",
            "https://[::1]/admin",
            "https://169.254.169.254/latest/meta-data/",
            "https://efts.sec.gov:8443/LATEST/search-index",
            "https://evil.example.com/steal",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(SSRFBlockedError):
                    validate_public_https_url(url, dns_resolver=_public_dns)

    def test_blocks_private_cgnat_and_metadata_dns_resolutions(self) -> None:
        private_ips = [
            "127.0.0.1",
            "10.0.0.5",
            "100.64.0.12",
            "169.254.169.254",
            "172.16.5.4",
            "192.168.1.1",
            "::1",
            "fe80::1",
            "fc00::1",
            "::ffff:127.0.0.1",
        ]
        for ip_addr in private_ips:
            with self.subTest(ip=ip_addr):
                with self.assertRaises(SSRFBlockedError):
                    validate_public_https_url(
                        "https://efts.sec.gov/LATEST/search-index",
                        dns_resolver=lambda _h, _p, ip=ip_addr: [ip],
                    )

    def test_allows_official_sec_edgar_hosts_with_public_ip(self) -> None:
        for url in (
            "https://efts.sec.gov/LATEST/search-index?forms=D",
            "https://data.sec.gov/submissions/CIK0002168683.json",
            "https://www.sec.gov/Archives/edgar/data/2168683/000216868326000001/primary_doc.xml",
        ):
            validated = validate_public_https_url(url, dns_resolver=_public_dns)
            self.assertEqual(validated, url)

    def test_user_agent_sanitization_blocks_crlf_and_empty(self) -> None:
        self.assertEqual(sanitize_sec_user_agent(None), DEFAULT_USER_AGENT)
        self.assertEqual(sanitize_sec_user_agent("abc"), DEFAULT_USER_AGENT)
        cleaned = sanitize_sec_user_agent("MyApp/1.0\r\nX-Evil: 1 (ops@example.com)")
        self.assertNotIn("\r", cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertIn("MyApp/1.0", cleaned)

    def test_retries_429_with_retry_after_and_respects_throttle(self) -> None:
        sleeps: List[float] = []
        clock_val = [100.0]
        attempts = {"count": 0}
        seen_headers: List[str] = []

        def fake_clock() -> float:
            return clock_val[0]

        def fake_sleep(sec: float) -> None:
            sleeps.append(sec)
            clock_val[0] += sec

        class _Opener:
            def open(self, req: urllib.request.Request, timeout: float = 10.0) -> Any:
                attempts["count"] += 1
                seen_headers.append(req.get_header("User-agent") or "")
                if attempts["count"] == 1:
                    hdrs = Message()
                    hdrs["Retry-After"] = "0.5"
                    raise urllib.error.HTTPError(
                        req.full_url, 429, "Too Many Requests", hdrs, None
                    )
                return _FakeResponse(json.dumps({"ok": True}).encode("utf-8"))

        fetcher = SafeHttpFetcher(
            max_retries=2,
            min_interval_seconds=0.12,
            dns_resolver=_public_dns,
            sleep_fn=fake_sleep,
            clock_fn=fake_clock,
            opener_factory=lambda: _Opener(),  # type: ignore[return-value]
        )
        res = fetcher.get_json("https://efts.sec.gov/LATEST/search-index?forms=D")
        self.assertEqual(res, {"ok": True})
        self.assertEqual(attempts["count"], 2)
        self.assertIn(0.5, sleeps)
        self.assertEqual(seen_headers[0], DEFAULT_USER_AGENT)

    def test_get_text_and_max_response_bytes_enforced(self) -> None:
        class _OversizedOpener:
            def open(self, req: urllib.request.Request, timeout: float = 10.0) -> Any:
                return _FakeResponse(b"<xml>" + b"A" * 5000 + b"</xml>")

        fetcher = SafeHttpFetcher(
            max_response_bytes=1024,
            min_interval_seconds=0.0,
            dns_resolver=_public_dns,
            opener_factory=lambda: _OversizedOpener(),  # type: ignore[return-value]
        )
        with self.assertRaises(FetchError):
            fetcher.get_text("https://www.sec.gov/Archives/edgar/data/1/2/primary_doc.xml")


if __name__ == "__main__":
    unittest.main()
