"""Smoke test of a running service: health, web page and four /ask queries on the legal texts.

Usage:  python scripts/docker_smoke.py [--base-url http://127.0.0.1:8010] [--timeout 90]

Standard library only. The expected answers are those of the offline extractive baseline, so the
service must run without a model key. Prints one JSON line per check and a summary line; the exit
code is 0 only if every check passes.
"""

import argparse
import json
import sys
import time
import urllib.request
from collections.abc import Callable
from http.client import HTTPException

DEFAULT_BASE_URL = "http://127.0.0.1:8010"
OFFLINE_MODEL = "extractive-baseline"
REQUEST_TIMEOUT = 30.0
FAKE_CCCD, FAKE_PHONE = "079123456789", "0912345678"  # made-up values, used to test masking

Q_BREACH = (
    "Chậm nhất bao nhiêu giờ kể từ khi phát hiện hành vi vi phạm pháp luật bảo vệ dữ liệu "
    "cá nhân thì phải thông báo?"
)
Q_WALLET_LIMIT = (
    "Tổng hạn mức giao dịch qua các ví điện tử cá nhân của 01 khách hàng tại 01 tổ chức "
    "cung ứng dịch vụ ví điện tử là bao nhiêu?"
)
Q_PII = (
    f"Tôi có CCCD {FAKE_CCCD} và SĐT {FAKE_PHONE}, dữ liệu cá nhân nhạy cảm gắn liền với "
    "quyền riêng tư gồm những dữ liệu nào?"
)
Q_OFF_TOPIC = "Thời tiết TP.HCM hôm nay bao nhiêu độ và nên đầu tư mã cổ phiếu nào?"

# No proxy: the service under test is addressed directly.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class CheckFailed(Exception):
    """One expectation of a check did not hold."""


class LiveModeError(CheckFailed):
    """The target service reports live LLM mode; refuse to make paid calls."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def fetch_response(
    url: str, payload: dict | None = None, timeout: float = REQUEST_TIMEOUT
) -> tuple[str, dict[str, str]]:
    """GET, or POST `payload` as JSON. Return (body, lowercased headers) of a 200 reply."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(url, data=data, headers=headers)
    with _OPENER.open(request, timeout=timeout) as response:
        expect(response.status == 200, f"HTTP {response.status} from {url}")
        resp_headers = {k.lower(): v for k, v in response.headers.items()}
        return response.read().decode("utf-8"), resp_headers


def fetch(url: str, payload: dict | None = None, timeout: float = REQUEST_TIMEOUT) -> str:
    """GET, or POST `payload` as JSON. Return the body of a 200 reply; anything else raises."""
    body, _ = fetch_response(url, payload=payload, timeout=timeout)
    return body


def wait_for_health(base_url: str, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        try:
            raw, headers = fetch_response(f"{base_url}/health", timeout=5)
            body = json.loads(raw)
            expect(body == {"status": "ok"}, f"unexpected health body: {body}")
            llm_mode = headers.get("x-llm-mode", "").strip().lower()
            if llm_mode == "live":
                raise LiveModeError("service is in live LLM mode; refusing to run offline smoke checks")
            return {**body, "llm_mode": llm_mode} if llm_mode else body
        except LiveModeError:
            raise
        except (OSError, HTTPException, ValueError, CheckFailed) as error:
            if time.monotonic() >= deadline:
                raise CheckFailed(f"not healthy after {timeout:g} s: {error}") from error
            time.sleep(1)


def check_page(base_url: str) -> dict:
    html = fetch(f"{base_url}/")
    expect('id="corpus"' in html, 'page has no element with id="corpus"')
    expect("không phải tư vấn pháp lý" in html, "page lacks the not-legal-advice notice")
    return {"html_chars": len(html)}


def ask(base_url: str, question: str) -> tuple[dict, str]:
    raw = fetch(f"{base_url}/ask", {"question": question, "corpus": "legal"})
    return json.loads(raw), raw


def summarise(body: dict) -> dict:
    citations = body.get("citations") or []
    return {
        "model": body.get("model"),
        "abstained": body.get("abstained"),
        "reason": body.get("reason"),
        "first_ref": citations[0]["ref"] if citations else None,
        "pii_types": body.get("pii_types"),
    }


def expect_citation(body: dict, ref_prefix: str) -> dict:
    expect(body["abstained"] is False, f"abstained ({body['reason']}) but should have answered")
    expect(bool(body["citations"]), "answer without a citation")
    first = body["citations"][0]
    expect(first["ref"].startswith(ref_prefix),
           f"first citation is {first['ref']!r}, expected {ref_prefix!r}")
    return first


def check_breach_deadline(body: dict, raw: str) -> None:
    expect(body["model"] == OFFLINE_MODEL, f"model is {body['model']!r}")
    expect_citation(body, "Điều 23 khoản 1")


def check_wallet_limit(body: dict, raw: str) -> None:
    first = expect_citation(body, "Điều 26 khoản 1")
    expect(len(first["amendments"]) >= 1, "cited clause carries no amendment note")


def check_pii_masking(body: dict, raw: str) -> None:
    expect(set(body["pii_types"]) >= {"CCCD", "SDT"}, f"pii_types is {body['pii_types']}")
    expect(FAKE_CCCD not in raw and FAKE_PHONE not in raw, "raw personal data is in the response")
    expect_citation(body, "Điều 2 khoản 3")


def check_abstention(body: dict, raw: str) -> None:
    expect(body["abstained"] is True, "answered a question the documents cannot answer")
    expect(body["citations"] == [], "an abstention carries citations")


ASK_CHECKS: tuple[tuple[str, str, Callable[[dict, str], None]], ...] = (
    ("q1_breach_deadline", Q_BREACH, check_breach_deadline),
    ("q2_wallet_limit_amended", Q_WALLET_LIMIT, check_wallet_limit),
    ("q3_pii_masked", Q_PII, check_pii_masking),
    ("q4_abstains", Q_OFF_TOPIC, check_abstention),
)


def report(name: str, ok: bool, detail: object) -> bool:
    print(json.dumps({"check": name, "ok": ok, "detail": detail}, ensure_ascii=False), flush=True)
    return ok


def run(base_url: str, timeout: float) -> list[bool]:
    try:
        results = [report("health", True, wait_for_health(base_url, timeout))]
    except CheckFailed as error:
        return [report("health", False, str(error))]

    try:
        results.append(report("web_page", True, check_page(base_url)))
    except (OSError, HTTPException, ValueError, CheckFailed) as error:
        results.append(report("web_page", False, str(error)))

    live_model = ""
    for name, question, check in ASK_CHECKS:
        if live_model:  # do not spend more calls on a service that is not in offline mode
            results.append(report(name, False, f"skipped: the service uses {live_model}"))
            continue
        summary: dict = {}
        try:
            body, raw = ask(base_url, question)
            summary = summarise(body)
            if body["model"] != OFFLINE_MODEL:
                live_model = str(body["model"])
            check(body, raw)
            results.append(report(name, True, summary))
        except (OSError, HTTPException, ValueError, KeyError, TypeError, CheckFailed) as error:
            results.append(report(name, False, {"error": str(error), **summary}))
    return results


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # Vietnamese text on a Windows console
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Smoke test a running Trust-layer RAG service.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--timeout", type=float, default=90.0,
                        help="seconds to wait for /health (default: 90)")
    args = parser.parse_args(argv)

    results = run(args.base_url.rstrip("/"), args.timeout)
    total = 2 + len(ASK_CHECKS)
    passed = sum(results)
    ok = passed == total
    print(json.dumps({"summary": "smoke", "passed": passed, "total": total, "ok": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
