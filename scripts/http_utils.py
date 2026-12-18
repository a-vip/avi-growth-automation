"""IPv4-preferred HTTP helper with exponential-backoff retries.

GitHub Actions ubuntu-latest runners intermittently resolve dual-stack domains to
IPv6 addresses with no egress route, causing `Errno 101: Network is unreachable`.
This module prioritizes AF_INET (IPv4) results and retries transient network errors.
"""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request

_ORIG_GETADDRINFO = socket.getaddrinfo
_PATCHED = False


def enable_ipv4_preferred() -> None:
    """Monkey-patch socket.getaddrinfo once so IPv4 addresses are tried first."""
    global _PATCHED
    if _PATCHED:
        return

    def _ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
        res = _ORIG_GETADDRINFO(host, port, family, type, proto, flags)
        ipv4 = [r for r in res if r[0] == socket.AF_INET]
        return ipv4 if ipv4 else res

    socket.getaddrinfo = _ipv4_first  # type: ignore[assignment]
    _PATCHED = True


def fetch_bytes(
    url_or_req: str | urllib.request.Request,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
    retries: int = 3,
    backoff: float = 1.5,
) -> bytes:
    """Fetch URL bytes preferring IPv4 with retry/backoff on transient failures."""
    enable_ipv4_preferred()
    if isinstance(url_or_req, str):
        req = urllib.request.Request(url_or_req, headers=headers or {})
    else:
        req = url_or_req

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            # Retry only 429 / 5xx server errors
            if e.code not in (429, 500, 502, 503, 504) or attempt == retries:
                raise
            last_err = e
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            last_err = e
            if attempt == retries:
                raise
        time.sleep(backoff * attempt)
    if last_err:
        raise last_err
    raise RuntimeError("fetch_bytes failed without exception")
