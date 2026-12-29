"""The ESPN admission limit is shared and is on the default route transport."""

import ast
import io
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

import pytest

import espn_budget
import paced_http


HOST = "site.web.api.espn.com"
URL = f"https://{HOST}/apis/site/v2/sports/hockey/nhl/summary"


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite3"
    monkeypatch.setattr(espn_budget, "DB", path)
    return path


def test_separate_process_reservations_leave_capacity_for_live_requests(ledger, monkeypatch):
    subprocess.run(
        [sys.executable, "-c",
         "import espn_budget, sys; path, host = sys.argv[1:]; "
         "assert all(espn_budget.reserve(path, host, False)[1] is None for _ in range(22))",
         str(ledger), HOST],
            cwd=Path(__file__).resolve().parent,
        check=True,
    )
    assert espn_budget.reserve(ledger, HOST, False)[1] == "shared request limit"
    for _ in range(8):
        assert espn_budget.reserve(ledger, HOST, True)[1] is None
    assert espn_budget.reserve(ledger, HOST, True)[1] == "shared request limit"
    assert espn_budget.reserve(ledger, "sports.core.api.espn.com", True)[1] is None

    now = espn_budget.time.time()
    monkeypatch.setattr(espn_budget.time, "time", lambda: now + espn_budget.WINDOW + 1)
    assert espn_budget.reserve(ledger, HOST, True)[1] is None


def test_default_fetchers_share_admission_before_any_network_work(ledger, monkeypatch):
    monkeypatch.setattr(espn_budget, "RATE", 2)

    class Response(io.BytesIO):
        status = 200

    calls = []

    def urlopen(request, **kwargs):
        calls.append(request.full_url)
        return Response(b'{"ok": true}')

    monkeypatch.setattr(paced_http.urllib.request, "urlopen", urlopen)
    reader = paced_http.Fetcher(on_exhausted="refuse", host_budget=0)
    other = paced_http.Fetcher(on_exhausted="refuse", host_budget=0)
    assert reader.json(URL, ttl=20) == {"ok": True}
    assert reader.json(URL, ttl=20) == {"ok": True}
    assert other.text(URL + "?format=text") == '{"ok": true}'
    with pytest.raises(paced_http.BudgetExhausted, match="shared request limit"):
        reader.fetch(URL + "?event=1")
    assert calls == [URL, URL + "?format=text"]


def test_two_refused_endpoints_stop_other_espn_requests(ledger, monkeypatch):
    calls = []

    def deny(request, **kwargs):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(paced_http.urllib.request, "urlopen", deny)
    reader = paced_http.Fetcher(on_exhausted="refuse", retry_waits=())
    for url in (URL, URL + "?event=1", URL.replace("summary", "scoreboard")):
        with pytest.raises(HTTPError):
            reader.fetch(url)
    with pytest.raises(paced_http.BudgetExhausted, match="upstream cooldown"):
        reader.fetch(URL)
    assert len(calls) == 3


def test_retry_after_is_shared_with_other_processes(ledger):
    espn_budget.record_refusal(ledger, HOST, "/scoreboard", 429, "120")
    wait, reason = espn_budget.reserve(ledger, HOST, True)
    assert reason == "upstream cooldown"
    assert 119 <= wait <= 120


def test_routes_keep_espn_api_endpoints_in_the_shared_client():
    routes = Path(__file__).resolve().parent / "routers"
    offenders = []
    for source in routes.rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text())):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if not node.value.startswith(("http://", "https://", "//")):
                continue
            host = urlsplit(node.value).hostname
            if espn_budget.is_espn(host) and host != "www.espn.com":
                offenders.append(f"{source.relative_to(routes)}:{node.lineno}")
    assert offenders == [], "Use espn_client for ESPN endpoints: " + ", ".join(offenders)
