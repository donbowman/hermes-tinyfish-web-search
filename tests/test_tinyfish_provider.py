"""Unit tests for the TinyFish Web Search Provider."""

from unittest.mock import MagicMock, patch

import pytest
from hermes_tinyfish_web_search.provider import (
    TinyFishWebSearchProvider,
    _parse_retry_after,
    _reset_client_for_tests,
)


@pytest.fixture(autouse=True)
def reset_client():
    _reset_client_for_tests()
    yield
    _reset_client_for_tests()


def test_is_available_without_key(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)
    provider = TinyFishWebSearchProvider()
    assert not provider.is_available()


def test_is_available_with_key(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()
    assert provider.is_available()


def test_supports_capabilities():
    provider = TinyFishWebSearchProvider()
    assert provider.supports_search()
    assert provider.supports_extract()


def test_search_unconfigured(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)
    provider = TinyFishWebSearchProvider()
    result = provider.search("test query")
    assert not result["success"]
    assert "not set" in result["error"]


def test_extract_unconfigured(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)
    provider = TinyFishWebSearchProvider()
    results = provider.extract(["https://example.com"])
    assert len(results) == 1
    assert "not set" in results[0]["error"]


def test_search_success(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.is_success = True
    mock_response.json.return_value = {
        "query": "test query",
        "results": [
            {
                "position": 1,
                "site_name": "example.com",
                "title": "Example Result",
                "snippet": "A relevant snippet about the test query.",
                "url": "https://example.com/result",
            },
            {
                "position": 2,
                "site_name": "docs.example.com",
                "title": "Another Result",
                "snippet": "More relevant content.",
                "url": "https://docs.example.com/result",
            },
        ],
        "total_results": 2,
        "page": 0,
    }

    mock_client = MagicMock()
    mock_client.get.return_value = mock_response

    with patch(
        "hermes_tinyfish_web_search.provider._get_client",
        return_value=mock_client,
    ):
        result = provider.search("test query")

        assert result["success"]
        assert len(result["data"]["web"]) == 2

        first = result["data"]["web"][0]
        assert first["url"] == "https://example.com/result"
        assert first["title"] == "Example Result"
        assert first["description"] == "A relevant snippet about the test query."


def test_extract_success(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.is_success = True
    mock_response.json.return_value = {
        "results": [
            {
                "url": "https://example.com/test",
                "final_url": "https://example.com/test",
                "title": "Extracted Page",
                "description": "A test page for extraction.",
                "language": "en",
                "author": None,
                "published_date": None,
                "format": "markdown",
                "text": "# Extracted Page\n\nThis is extracted content.",
                "latency_ms": 1234,
            }
        ],
        "errors": [],
    }

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response

    with patch(
        "hermes_tinyfish_web_search.provider._get_client",
        return_value=mock_client,
    ):
        results = provider.extract(["https://example.com/test"])

        assert len(results) == 1
        res = results[0]
        assert res["url"] == "https://example.com/test"
        assert res["title"] == "Extracted Page"
        assert res["content"] == "# Extracted Page\n\nThis is extracted content."
        assert "error" not in res


def test_extract_with_errors(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.is_success = True
    mock_response.json.return_value = {
        "results": [
            {
                "url": "https://example.com/good",
                "final_url": "https://example.com/good",
                "title": "Good Page",
                "format": "markdown",
                "text": "Good content.",
            }
        ],
        "errors": [
            {
                "url": "https://example.com/bad",
                "error": "page_not_found",
                "status": 404,
            }
        ],
    }

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response

    with patch(
        "hermes_tinyfish_web_search.provider._get_client",
        return_value=mock_client,
    ):
        results = provider.extract(
            ["https://example.com/good", "https://example.com/bad"]
        )

        assert len(results) == 2
        assert results[0]["url"] == "https://example.com/good"
        assert "error" not in results[0]
        assert results[1]["url"] == "https://example.com/bad"
        assert "page_not_found" in results[1]["error"]


def test_setup_schema():
    provider = TinyFishWebSearchProvider()
    schema = provider.get_setup_schema()
    assert schema["name"] == "TinyFish"
    assert len(schema["env_vars"]) == 1
    assert schema["env_vars"][0]["key"] == "TINYFISH_API_KEY"


def test_api_error_401(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()

    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_response.is_success = False

    mock_client = MagicMock()
    mock_client.get.return_value = mock_response

    with patch(
        "hermes_tinyfish_web_search.provider._get_client",
        return_value=mock_client,
    ):
        result = provider.search("test query")

        assert not result["success"]
        assert "Invalid TINYFISH_API_KEY" in result["error"]


def test_api_error_429_with_retry_after_seconds(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")
    provider = TinyFishWebSearchProvider()

    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_response.headers = {"Retry-After": "60"}
    mock_response.is_success = False

    mock_client = MagicMock()
    mock_client.get.return_value = mock_response

    with patch(
        "hermes_tinyfish_web_search.provider._get_client",
        return_value=mock_client,
    ):
        result = provider.search("test query")

        assert not result["success"]
        assert "rate limit exceeded" in result["error"]
        assert "60 seconds" in result["error"]


def test_parse_retry_after_seconds():
    assert _parse_retry_after("90") == "90 seconds"


def test_parse_retry_after_none():
    assert _parse_retry_after(None) == "unknown delay"


def test_parse_retry_after_empty():
    assert _parse_retry_after("") == "unknown delay"
