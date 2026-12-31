#!/usr/bin/env python3
"""status_check - a tiny HTTP health/status probe.

Fetches a URL and reports the status code and a small set of response
headers as JSON. Exits 0 when every expectation holds, 1 otherwise.

It is the verification step of this repository's deploy pipeline:
after the baseline playbook applies, the probe confirms the target
answers the way the baseline says it should - for a gated bench, that
means a stranger is refused (401) and the security headers are intact.

Standard library only. No dependencies.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request

REPORT_HEADERS = [
    "cache-control",
    "www-authenticate",
    "x-content-type-options",
    "x-frame-options",
    "strict-transport-security",
    "referrer-policy",
]


def probe(url, timeout=10):
    """Fetch url and return a result dict. HTTP error statuses are
    answers, not exceptions - a 401 from a gate is a healthy reply."""
    req = urllib.request.Request(
        url, method="GET", headers={"User-Agent": "status-check/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            headers = {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as exc:
        status = exc.code
        headers = (
            {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"url": url, "reachable": False, "error": str(exc)}
    return {
        "url": url,
        "reachable": True,
        "status": status,
        "headers": {h: headers[h] for h in REPORT_HEADERS if h in headers},
    }


def check(result, expect_status=None, expect_headers=None):
    """Return a list of failure strings; empty means every
    expectation held."""
    if not result.get("reachable"):
        return ["unreachable: %s" % result.get("error", "unknown error")]
    failures = []
    if expect_status is not None and result["status"] != expect_status:
        failures.append(
            "status %s != expected %s" % (result["status"], expect_status)
        )
    for spec in expect_headers or []:
        name, _, needle = spec.partition("=")
        name = name.strip().lower()
        actual = result["headers"].get(name)
        if actual is None:
            failures.append("header %s missing" % name)
        elif needle and needle not in actual:
            failures.append(
                "header %s=%r does not contain %r" % (name, actual, needle)
            )
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Probe a URL and verify its status code and headers."
    )
    parser.add_argument("url")
    parser.add_argument("--expect-status", type=int, default=None)
    parser.add_argument(
        "--expect-header",
        action="append",
        default=[],
        metavar="NAME=SUBSTRING",
        help="Require a response header containing SUBSTRING. Repeatable.",
    )
    parser.add_argument("--timeout", type=float, default=10)
    args = parser.parse_args(argv)

    result = probe(args.url, timeout=args.timeout)
    failures = check(result, args.expect_status, args.expect_header)
    result["ok"] = not failures
    if failures:
        result["failures"] = failures
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
