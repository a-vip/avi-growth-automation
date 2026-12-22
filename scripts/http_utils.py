"""IPv4-preferred HTTP helper with exponential-backoff retries.

GitHub Actions ubuntu-latest runners intermittently resolve dual-stack domains to
IPv6 addresses with no egress route, causing `Errno 101: Network is unreachable`.
This module prioritizes AF_INET (IPv4) results and retries transient network errors.
"""

from __future__ import annotations

import random
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request

CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
)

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
    """Fetch URL bytes preferring curl IPv4 HTTP/2 + Chrome headers, falling back to urllib IPv4."""
    enable_ipv4_preferred()
    if isinstance(url_or_req, str):
        url = url_or_req
        merged_headers = {
            "User-Agent": CHROME_UA,
            "Accept": "application/json,text/xml,application/xml,text/html;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if headers:
            merged_headers.update(headers)
        req = urllib.request.Request(url, headers=merged_headers)
    else:
        req = url_or_req
        url = req.full_url
        merged_headers = dict(req.header_items())
        merged_headers.setdefault("User-Agent", CHROME_UA)

    last_err: Exception | None = None

    # Primary: curl -4 --http2 --compressed (avoids Hostinger hcdn Python TLS/urllib tarpits)
    if shutil.which("curl") and req.get_method() == "GET":
        for attempt in range(1, retries + 1):
            cmd = [
                "curl", "-4", "-sS", "-L", "--http2", "--compressed",
                "--max-time", str(int(max(5, timeout))),
                "-w", "\n__HTTP_CODE__:%{http_code}",
            ]
            for hk, hv in merged_headers.items():
                cmd.extend(["-H", f"{hk}: {hv}"])
            cmd.append(url)
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
                raw = proc.stdout or b""
                marker = b"\n__HTTP_CODE__:"
                if marker in raw:
                    body, code_b = raw.rsplit(marker, 1)
                    code = int(code_b.decode("ascii", errors="ignore").strip() or "0")
                    if 200 <= code < 300 and body:
                        return body
                    last_err = RuntimeError(f"curl HTTP {code}")
                    if code == 404:
                        raise last_err
                else:
                    last_err = RuntimeError((proc.stderr or b"").decode("utf-8", errors="replace").strip() or f"curl rc={proc.returncode}")
            except Exception as e:
                last_err = e
                if isinstance(e, RuntimeError) and "HTTP 404" in str(e):
                    raise
            if attempt < retries:
                time.sleep(backoff * attempt + random.uniform(0.2, 0.8))

    # Fallback: urllib IPv4-preferred with retry/backoff
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == retries:
                raise
            last_err = e
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            last_err = e
            if attempt == retries:
                raise
        time.sleep(backoff * attempt + random.uniform(0.2, 0.8))
    if last_err:
        raise last_err
    raise RuntimeError("fetch_bytes failed without exception")
