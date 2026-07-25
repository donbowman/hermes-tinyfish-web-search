"""Unit tests for TinyFish tools."""

import json
from unittest.mock import MagicMock, patch

import pytest
from hermes_tinyfish_web_search.tools import (
    _check_available,
    _handle_search,
    _handle_extract_single,
    _handle_extract_batch,
    _handle_browser_create,
    _handle_browser_terminate,
    _handle_agent,
)


def test_check_available_without_key(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)
    assert not _check_available()


def test_check_available_with_key(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    assert _check_available()


def test_handle_search(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "query": "test",
        "results": [
            {
                "position": 1,
                "site_name": "example.com",
                "title": "Example",
                "snippet": "A test snippet.",
                "url": "https://example.com",
            },
        ],
        "total_results": 1,
        "page": 0,
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_search_api",
        return_value=mock_data,
    ):
        result = json.loads(_handle_search({"query": "test"}))
        assert len(result["results"]) == 1
        assert result["results"][0]["title"] == "Example"
        assert result["results"][0]["url"] == "https://example.com"
        assert result["total_results"] == 1


def test_handle_search_with_optional_params(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {"query": "news query", "results": [], "total_results": 0, "page": 0}

    with patch(
        "hermes_tinyfish_web_search.provider.call_search_api",
        return_value=mock_data,
    ) as mock_call:
        _handle_search(
            {
                "query": "news query",
                "location": "US",
                "language": "en",
                "domain_type": "news",
                "recency_minutes": 1440,
            }
        )

        mock_call.assert_called_with(
            query="news query",
            location="US",
            language="en",
            include_domains=None,
            exclude_domains=None,
            recency_minutes=1440,
            after_date=None,
            before_date=None,
            domain_type="news",
            pub_year_min=None,
            pub_year_max=None,
            page=None,
            purpose=None,
        )


def test_handle_search_missing_query():
    result = json.loads(_handle_search({}))
    assert "error" in result
    assert "required" in result["error"]


def test_handle_search_api_error(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")

    with patch(
        "hermes_tinyfish_web_search.provider.call_search_api",
        side_effect=ValueError("Invalid API key"),
    ):
        result = json.loads(_handle_search({"query": "test"}))
        assert result["error"] == "Invalid API key"


def test_handle_extract_single(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "results": [
            {
                "url": "https://example.com",
                "final_url": "https://example.com",
                "title": "Example Page",
                "description": "A description",
                "language": "en",
                "format": "markdown",
                "text": "# Example\n\nPage content here.",
            }
        ],
        "errors": [],
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_fetch_api",
        return_value=mock_data,
    ):
        result = json.loads(
            _handle_extract_single(
                {"url": "https://example.com", "format": "markdown"}
            )
        )
        assert len(result["results"]) == 1
        assert result["results"][0]["title"] == "Example Page"
        assert "# Example" in result["results"][0]["text"]


def test_handle_extract_single_missing_url():
    result = json.loads(_handle_extract_single({}))
    assert "error" in result
    assert "required" in result["error"]


def test_handle_extract_batch(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "results": [
            {
                "url": "https://example.com/a",
                "title": "Page A",
                "format": "markdown",
                "text": "Content A",
            },
            {
                "url": "https://example.com/b",
                "title": "Page B",
                "format": "markdown",
                "text": "Content B",
            },
        ],
        "errors": [],
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_fetch_api",
        return_value=mock_data,
    ):
        result = json.loads(
            _handle_extract_batch(
                {"urls": ["https://example.com/a", "https://example.com/b"]}
            )
        )
        assert len(result["results"]) == 2
        assert result["results"][0]["title"] == "Page A"
        assert result["results"][1]["title"] == "Page B"


def test_handle_extract_batch_missing_urls():
    result = json.loads(_handle_extract_batch({}))
    assert "error" in result
    assert "required" in result["error"]


def test_handle_extract_batch_wrong_type():
    result = json.loads(_handle_extract_batch({"urls": "not-a-list"}))
    assert "error" in result


def test_handle_browser_create(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "session_id": "br-a1b2c3d4",
        "cdp_url": "wss://example.tinyfish.io/cdp",
        "base_url": "https://example.tinyfish.io",
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_browser_create_api",
        return_value=mock_data,
    ):
        result = json.loads(
            _handle_browser_create({"url": "https://example.com"})
        )
        assert result["session_id"] == "br-a1b2c3d4"
        assert result["cdp_url"] == "wss://example.tinyfish.io/cdp"
        assert result["base_url"] == "https://example.tinyfish.io"


def test_handle_browser_create_with_timeout(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "session_id": "br-xyz",
        "cdp_url": "wss://example.tinyfish.io/cdp",
        "base_url": "https://example.tinyfish.io",
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_browser_create_api",
        return_value=mock_data,
    ) as mock_call:
        _handle_browser_create(
            {"url": "https://example.com", "timeout_seconds": 600}
        )

        mock_call.assert_called_with(
            url="https://example.com",
            timeout_seconds=600,
        )


def test_handle_browser_terminate(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")

    with patch(
        "hermes_tinyfish_web_search.provider.call_browser_terminate_api",
        return_value=None,
    ):
        result = json.loads(
            _handle_browser_terminate({"session_id": "br-a1b2c3d4"})
        )
        assert result["session_id"] == "br-a1b2c3d4"
        assert result["terminated"] is True


def test_handle_browser_terminate_missing_session_id():
    result = json.loads(_handle_browser_terminate({}))
    assert "error" in result
    assert "required" in result["error"]


def test_handle_agent(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    mock_data = {
        "run_id": "run_abc123",
        "status": "COMPLETED",
        "started_at": "2024-01-01T00:00:00Z",
        "finished_at": "2024-01-01T00:00:30Z",
        "num_of_steps": 5,
        "result": {"product": "Test Product", "price": "$9.99"},
        "error": None,
    }

    with patch(
        "hermes_tinyfish_web_search.provider.call_agent_run_api",
        return_value=mock_data,
    ):
        result = json.loads(
            _handle_agent(
                {
                    "url": "https://shop.example.com",
                    "goal": "Extract the first product name and price",
                }
            )
        )
        assert result["run_id"] == "run_abc123"
        assert result["status"] == "COMPLETED"
        assert result["result"]["product"] == "Test Product"
        assert result["num_of_steps"] == 5


def test_handle_agent_missing_url():
    result = json.loads(_handle_agent({"goal": "Do something"}))
    assert "error" in result
    assert "required" in result["error"]


def test_handle_agent_missing_goal():
    result = json.loads(_handle_agent({"url": "https://example.com"}))
    assert "error" in result
    assert "required" in result["error"]
