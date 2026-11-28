"""POD Margin Sentinel - High-Performance Threaded HTTP Server (Port 8120).

Zero-dependency Python 3.10+ Standard Library HTTP & Static Server.
"""

from typing import Optional
import http.server
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Dict, Any

from .fee_structures import PLATFORM_FEES, CATALOG_BENCHMARKS, get_benchmarks_list
from .margin_engine import MarginEngine


def _is_local_origin(origin) -> bool:
    """Browser Origin check. No Origin header = non-browser client (CLI/agent): allowed.
    Otherwise only http(s)://localhost / 127.0.0.1 / [::1] pages may call this API, so a
    random website can't drive the local server from the user's browser (CSRF)."""
    if not origin:
        return True
    from urllib.parse import urlparse
    try:
        u = urlparse(origin)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and u.hostname in ("localhost", "127.0.0.1", "::1")


def _cors_origin(handler) -> str:
    origin = handler.headers.get("Origin")
    return origin if origin and _is_local_origin(origin) else "http://127.0.0.1"



def _default_bind_host() -> str:
    """Bind address: localhost unless explicitly opted in via $ZOTH_BIND_HOST or
    $HOST (IP literal only; zsh sets HOST to the hostname) or --host."""
    import ipaddress, os
    for var in ("ZOTH_BIND_HOST", "HOST"):
        val = os.environ.get(var, "").strip()
        if val == "localhost":
            return "127.0.0.1"
        if val:
            try:
                ipaddress.ip_address(val)
                return val
            except ValueError:
                pass
    return "127.0.0.1"


PORT = int(os.environ.get("MARGIN_SENTINEL_PORT", 8120))
START_TIME = time.time()

_TRUSTED_HOSTS = ("127.0.0.1", "localhost", "::1")
_MAX_BODY_BYTES = 1_048_576  # 1 MiB cap on JSON request bodies.


class _BadRequest(Exception):
    """Malformed request (bad Content-Length or JSON body) → HTTP 400."""


class _BodyTooLarge(Exception):
    """Oversized request body → HTTP 413."""


def _is_trusted_host(value) -> bool:
    """True only for loopback Host headers (DNS-rebinding guard)."""
    if not value:
        return False
    host = str(value).split("@")[-1].split(",")[0].strip()
    if host.startswith("["):
        hostname = host[1:].split("]")[0]
    else:
        hostname = host.split(":")[0].strip().lower()
    return hostname in _TRUSTED_HOSTS


def _parse_float(value, default, minimum=None, maximum=None, name="parameter"):
    """Bounded float parsing (raises _BadRequest on garbage)."""
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise _BadRequest(f"Invalid {name}: must be a number")
    if minimum is not None:
        number = max(number, minimum)
    if maximum is not None:
        number = min(number, maximum)
    return number

TELEMETRY = {
    "calculations_performed": 0,
    "break_evens_solved": 0,
    "platform_comparisons": 0,
    "coupon_stress_tests": 0
}

PUBLIC_DIR = Path(__file__).resolve().parent.parent.parent / "public"

class MarginSentinelHandler(http.server.SimpleHTTPRequestHandler):
    """Zero-dependency HTTP Handler for POD Margin Sentinel API and Web UI."""

    server_version = "POD-Margin"
    sys_version = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def _deny_non_loopback_host(self) -> bool:
        """Reject DNS-rebinding style Host headers with 403. True when denied."""
        if not _is_trusted_host(self.headers.get("Host", "")):
            self._send_json({"error": "Forbidden: non-loopback Host header"}, status=403)
            return True
        return False

    def _send_security_headers(self) -> None:
        """Loopback-hardened security headers on every response.

        No X-Frame-Options on purpose: it cannot express an allowlist and
        SAMEORIGIN would break the first-party Studio embed on :3000. The
        CSP frame-ancestors allowlist below is the enforced policy.
        """
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        # NOTE: script/style 'unsafe-inline' covers this page's own first-party
        # init script + presentational attributes (audited: no eval, no remote
        # code, no external fetches — all copy, links, and fonts are same-origin
        # or plain anchors).
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data: https://fonts.gstatic.com; "
            "connect-src 'self' http://127.0.0.1:* http://localhost:*; "
            "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000 http://127.0.0.1:* http://localhost:*; "
            "base-uri 'self'; "
            "object-src 'none'",
        )

    def end_headers(self) -> None:
        self._send_security_headers()
        super().end_headers()

    def _read_json_body(self) -> Dict[str, Any]:
        """Read and parse JSON request body (1 MiB cap; errors raise)."""
        raw_len = (self.headers.get("Content-Length", "0") or "0").split(",")[0].strip()
        try:
            content_len = int(raw_len) if raw_len else 0
        except ValueError:
            raise _BadRequest("Invalid Content-Length")
        if content_len < 0:
            raise _BadRequest("Invalid Content-Length")
        if content_len > _MAX_BODY_BYTES:
            raise _BodyTooLarge("Payload Too Large")
        if content_len == 0:
            return {}
        try:
            data = json.loads(self.rfile.read(content_len).decode("utf-8", errors="replace"))
        except json.JSONDecodeError as e:
            raise _BadRequest(f"Invalid JSON payload: {e}")
        return data if isinstance(data, dict) else {}

    def _send_json(self, data: Any, status: int = 200):
        body = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", _cors_origin(self))
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if self._deny_non_loopback_host():
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", _cors_origin(self))
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def do_GET(self):
        if self._deny_non_loopback_host():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/health", "/api/health"):
            self._send_json({
                "status": "healthy",
                "service": "pod-margin-sentinel",
                "version": "1.0.0",
                "port": PORT,
                "uptime_seconds": round(time.time() - START_TIME, 1)
            })
            return

        if path == "/api/stats":
            self._send_json({
                "telemetry": TELEMETRY,
                "uptime_seconds": round(time.time() - START_TIME, 1)
            })
            return

        if path == "/api/benchmarks":
            self._send_json({
                "count": len(CATALOG_BENCHMARKS),
                "benchmarks": get_benchmarks_list()
            })
            return

        # Fallback to static web assets
        super().do_GET()

    def do_POST(self):
        if self._deny_non_loopback_host():
            return
        if not _is_local_origin(self.headers.get("Origin")):
            _body = b'{"error": "cross-origin request blocked"}'
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(_body)))
            self.end_headers()
            self.wfile.write(_body)
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            payload = self._read_json_body()
        except _BodyTooLarge as e:
            self._send_json({"error": str(e)}, status=413)
            return
        except _BadRequest as e:
            self._send_json({"error": str(e)}, status=400)
            return

        try:
            if path == "/api/calculate":
                res = MarginEngine.calculate_order_profit(
                    retail_price=_parse_float(payload.get("retail_price", 34.99), 34.99, 0, 1e9, "retail_price"),
                    wholesale_cost=_parse_float(payload.get("wholesale_cost", 12.50), 12.50, 0, 1e9, "wholesale_cost"),
                    factory_shipping=_parse_float(payload.get("factory_shipping", 5.49), 5.49, 0, 1e9, "factory_shipping"),
                    shipping_charged=_parse_float(payload.get("shipping_charged", 0.0), 0.0, 0, 1e9, "shipping_charged"),
                    platform_key=payload.get("platform_key", "etsy_organic"),
                    discount_percent=_parse_float(payload.get("discount_percent", 0.0), 0.0, 0, 100, "discount_percent"),
                    ad_spend_per_order=_parse_float(payload.get("ad_spend_per_order", 0.0), 0.0, 0, 1e9, "ad_spend_per_order"),
                )
                TELEMETRY["calculations_performed"] += 1
                self._send_json({"profit_analysis": res, "status": "success"})
                return

            if path == "/api/compare":
                comparison = MarginEngine.compare_all_platforms(
                    retail_price=_parse_float(payload.get("retail_price", 34.99), 34.99, 0, 1e9, "retail_price"),
                    wholesale_cost=_parse_float(payload.get("wholesale_cost", 12.50), 12.50, 0, 1e9, "wholesale_cost"),
                    factory_shipping=_parse_float(payload.get("factory_shipping", 5.49), 5.49, 0, 1e9, "factory_shipping"),
                    shipping_charged=_parse_float(payload.get("shipping_charged", 0.0), 0.0, 0, 1e9, "shipping_charged"),
                )
                TELEMETRY["platform_comparisons"] += 1
                self._send_json({"platforms": comparison, "status": "success"})
                return

            if path == "/api/break_even":
                be_price = MarginEngine.calculate_break_even_price(
                    wholesale_cost=_parse_float(payload.get("wholesale_cost", 12.50), 12.50, 0, 1e9, "wholesale_cost"),
                    factory_shipping=_parse_float(payload.get("factory_shipping", 5.49), 5.49, 0, 1e9, "factory_shipping"),
                    shipping_charged=_parse_float(payload.get("shipping_charged", 0.0), 0.0, 0, 1e9, "shipping_charged"),
                    platform_key=payload.get("platform_key", "etsy_organic"),
                )
                rec_price = MarginEngine.recommend_retail_price(
                    wholesale_cost=_parse_float(payload.get("wholesale_cost", 12.50), 12.50, 0, 1e9, "wholesale_cost"),
                    factory_shipping=_parse_float(payload.get("factory_shipping", 5.49), 5.49, 0, 1e9, "factory_shipping"),
                    target_margin_percent=_parse_float(payload.get("target_margin_percent", 35.0), 35.0, 0, 100, "target_margin_percent"),
                    shipping_charged=_parse_float(payload.get("shipping_charged", 0.0), 0.0, 0, 1e9, "shipping_charged"),
                )
                TELEMETRY["break_evens_solved"] += 1
                self._send_json({
                    "break_even_retail_price": be_price,
                    "recommended_retail_price": rec_price,
                    "target_margin_percent": payload.get("target_margin_percent", 35.0),
                    "status": "success"
                })
                return

            if path == "/api/coupon_stress":
                evals = MarginEngine.evaluate_coupon_safety(
                    retail_price=_parse_float(payload.get("retail_price", 34.99), 34.99, 0, 1e9, "retail_price"),
                    wholesale_cost=_parse_float(payload.get("wholesale_cost", 12.50), 12.50, 0, 1e9, "wholesale_cost"),
                    factory_shipping=_parse_float(payload.get("factory_shipping", 5.49), 5.49, 0, 1e9, "factory_shipping"),
                    shipping_charged=_parse_float(payload.get("shipping_charged", 0.0), 0.0, 0, 1e9, "shipping_charged"),
                    platform_key=payload.get("platform_key", "etsy_organic"),
                    min_acceptable_margin=_parse_float(payload.get("min_acceptable_margin", 15.0), 15.0, 0, 100, "min_acceptable_margin"),
                )
                TELEMETRY["coupon_stress_tests"] += 1
                self._send_json({"coupon_analysis": evals, "status": "success"})
                return

            self._send_json({"error": f"Endpoint not found: {path}"}, status=404)
        except (_BadRequest, ValueError) as e:
            self._send_json({"error": f"Invalid request: {e}"}, status=400)

def run_server(port: int = PORT, host: Optional[str] = None):
    host = host or _default_bind_host()
    server_address = (host, port)
    httpd = http.server.ThreadingHTTPServer(server_address, MarginSentinelHandler)
    print(f"🚀 POD Margin Sentinel listening on http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down POD Margin Sentinel gracefully...")
        httpd.server_close()

if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(description="Run the HTTP server and web UI")
    _ap.add_argument("--host", default=None, help="Host interface (default: 127.0.0.1 or $ZOTH_BIND_HOST; use 0.0.0.0 only on trusted networks)")
    _ap.add_argument("--port", type=int, default=PORT)
    _a = _ap.parse_args()
    run_server(port=_a.port, host=_a.host)
