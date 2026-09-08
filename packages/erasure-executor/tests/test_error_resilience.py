"""Tests for browser error handling and resilience."""

import pytest

from erasure_executor.engine.retries import TaskExecutionError


def test_handle_browser_timeout():
    from erasure_executor.tasks.registry import _handle_browser_error

    class FakeTimeoutError(Exception):
        pass

    FakeTimeoutError.__name__ = "TimeoutError"

    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(FakeTimeoutError("Timeout 30000ms exceeded"), "https://spokeo.com", ".results")

    assert exc_info.value.transient is True
    assert "timeout" in str(exc_info.value).lower()


def test_handle_browser_selector_not_found():
    from erasure_executor.tasks.registry import _handle_browser_error

    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(Exception("selector '.foo' not found on page"), "https://spokeo.com", ".foo")

    assert exc_info.value.transient is False
    assert "selector" in str(exc_info.value).lower()


def test_handle_browser_navigation_failure():
    from erasure_executor.tasks.registry import _handle_browser_error

    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(Exception("net::ERR_NAME_NOT_RESOLVED"), "https://bad.example.com")

    assert exc_info.value.transient is True
    assert "navigation" in str(exc_info.value).lower()


def test_handle_browser_robots_blocked():
    from erasure_executor.connectors.browser import RobotsTxtBlocked
    from erasure_executor.tasks.registry import _handle_browser_error

    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(RobotsTxtBlocked("blocked"), "https://spokeo.com/robots.txt")

    assert exc_info.value.transient is False
    assert "robots" in str(exc_info.value).lower()


def test_handle_browser_already_wrapped():
    from erasure_executor.tasks.registry import _handle_browser_error

    original = TaskExecutionError("already wrapped", transient=False)
    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(original, "https://example.com")

    assert exc_info.value is original


def test_handle_browser_unknown_error():
    from erasure_executor.tasks.registry import _handle_browser_error

    with pytest.raises(TaskExecutionError) as exc_info:
        _handle_browser_error(RuntimeError("something unexpected"), "https://example.com")

    # Unknown errors default to transient
    assert exc_info.value.transient is True


# ---------------------------------------------------------------------------
# scrape.rendered must fail loudly, not return empty results
# ---------------------------------------------------------------------------

class _FakePage:
    def __init__(self, gate_match=None):
        self._gate_match = gate_match

    async def query_selector(self, selector):
        return self._gate_match


class _FakeBrowser:
    """Stands in for BrowserConnector, returning a canned status and page."""

    def __init__(self, status, gate_match=None, **kwargs):
        self._status = status
        self._page = _FakePage(gate_match)

    async def navigate(self, url, wait_for=None, timeout_ms=15000):
        return self._page, self._status

    async def get_html(self, page):
        return "<html></html>"

    async def extract(self, page, selectors):
        return {key: [] for key in selectors}

    async def close(self):
        return None


def _run_scrape(monkeypatch, status, gate_match=None, wait_for=".result-card"):
    from types import SimpleNamespace

    from erasure_executor.config import BrowserConfig
    from erasure_executor.connectors import browser as browser_mod
    from erasure_executor.tasks.registry import TaskExecutionContext, _execute_scrape_rendered

    monkeypatch.setattr(
        browser_mod,
        "BrowserConnector",
        lambda **kwargs: _FakeBrowser(status, gate_match),
    )

    ctx = TaskExecutionContext(
        config=SimpleNamespace(browser=BrowserConfig(), artifacts_root="/tmp"),
        params={},
        targets={"broker": {"base_url": "https://broker.test"}},
        state={},
    )
    task_input = {
        "target_id": "broker",
        "url_template": "/Jane-Doe/Springfield/IL",
        "wait_for": wait_for,
        "extract": {"fields": {"names": ".result-card .full-name"}},
    }
    return _execute_scrape_rendered(task_input, ctx, timeout_ms=5000)


def test_scrape_rendered_raises_on_404(monkeypatch):
    """A 404 must fail the task, not return an empty extraction.

    Otherwise a wrong URL template is indistinguishable from "no listings found",
    and a broken plan reports success forever.
    """
    with pytest.raises(TaskExecutionError) as exc_info:
        _run_scrape(monkeypatch, status=404)

    assert exc_info.value.transient is False
    assert exc_info.value.status_code == 404


def test_scrape_rendered_treats_503_as_transient(monkeypatch):
    with pytest.raises(TaskExecutionError) as exc_info:
        _run_scrape(monkeypatch, status=503)

    assert exc_info.value.transient is True


def test_scrape_rendered_raises_when_gate_selector_missing(monkeypatch):
    """A 200 whose wait_for selector never appears means the plan's selectors are stale."""
    with pytest.raises(TaskExecutionError) as exc_info:
        _run_scrape(monkeypatch, status=200, gate_match=None)

    assert exc_info.value.transient is False
    assert "selector_not_found" in str(exc_info.value)


def test_scrape_rendered_succeeds_on_200_with_gate(monkeypatch):
    result = _run_scrape(monkeypatch, status=200, gate_match=object())

    assert result["status"] == 200
    assert result["extracted"] == {"names": []}


def test_scrape_rendered_skips_gate_check_when_no_wait_for(monkeypatch):
    """Plans that declare no wait_for must not be forced through the gate check."""
    result = _run_scrape(monkeypatch, status=200, gate_match=None, wait_for=None)

    assert result["status"] == 200
