"""TinyFish web search + content extraction provider.

Subclasses :class:`agent.web_search_provider.WebSearchProvider`. Uses ``httpx``
to call the TinyFish Search and Fetch APIs.

Config keys this provider responds to::

    web:
      search_backend: "tinyfish"     # explicit per-capability
      extract_backend: "tinyfish"    # explicit per-capability
      backend: "tinyfish"            # shared fallback for both

Env var::

    TINYFISH_API_KEY=...
"""

from __future__ import annotations

import email.utils
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)

_TINYFISH_CLIENT: httpx.Client | None = None

_SEARCH_URL = "https://api.search.tinyfish.ai"
_FETCH_URL = "https://api.fetch.tinyfish.ai"
_BROWSER_URL = "https://api.browser.tinyfish.ai"
_AGENT_URL = "https://agent.tinyfish.ai"


# ---------------------------------------------------------------------------
# module-level helpers shared with tools.py
# ---------------------------------------------------------------------------


def _get_api_key() -> str:
    return (os.getenv("TINYFISH_API_KEY") or "").strip()


def _get_client() -> httpx.Client:
    """Lazy-create and cache an httpx Client.

    Raises ``ValueError`` when ``TINYFISH_API_KEY`` is unset.
    """
    global _TINYFISH_CLIENT

    if _TINYFISH_CLIENT is not None:
        return _TINYFISH_CLIENT

    api_key = _get_api_key()
    if not api_key:
        raise ValueError(
            "TINYFISH_API_KEY environment variable not set. "
            "Get your API key at https://agent.tinyfish.ai/api-keys"
        )

    _TINYFISH_CLIENT = httpx.Client(
        timeout=httpx.Timeout(120.0),
        headers={
            "X-API-Key": api_key,
            "Content-Type": "application/json",
            "User-Agent": "hermes-tinyfish-web-search/1.0.0",
        },
    )
    return _TINYFISH_CLIENT


def _reset_client_for_tests() -> None:
    """Drop the cached client so tests can re-instantiate cleanly."""
    global _TINYFISH_CLIENT
    if _TINYFISH_CLIENT is not None:
        _TINYFISH_CLIENT.close()
    _TINYFISH_CLIENT = None


def _parse_retry_after(header: str | None) -> str:
    """Parse a Retry-After header into a human-readable delay string."""
    if not header:
        return "unknown delay"
    header = header.strip()
    try:
        seconds = int(header)
        return f"{seconds} seconds"
    except ValueError:
        pass
    try:
        retry_date = email.utils.parsedate_to_datetime(header)
        now = datetime.now(timezone.utc)
        delta = (retry_date - now).total_seconds()
        if delta > 0:
            return f"{delta:.0f} seconds (until {retry_date.isoformat()})"
        return f"{retry_date.isoformat()}"
    except (ValueError, TypeError, OverflowError):
        pass
    return header


def _raise_for_status(resp: httpx.Response, url: str, label: str = "TinyFish") -> None:
    """Raise ``ValueError`` for non-2xx HTTP responses."""
    if resp.status_code == 401:
        raise ValueError(f"Invalid TINYFISH_API_KEY")
    if resp.status_code == 402:
        raise ValueError(f"{label} API: payment required — check your subscription")
    if resp.status_code == 403:
        raise ValueError(f"{label} API access denied: {resp.text}")
    if resp.status_code == 429:
        retry = _parse_retry_after(resp.headers.get("Retry-After"))
        raise ValueError(f"{label} API rate limit exceeded — retry after {retry}")
    if resp.status_code >= 500:
        raise ValueError(f"{label} API server error: {resp.status_code}")
    if not resp.is_success:
        raise ValueError(f"{label} API error {resp.status_code}: {resp.text}")


# ---------------------------------------------------------------------------
# public helpers for tools.py
# ---------------------------------------------------------------------------


def call_search_api(
    query: str,
    location: str | None = None,
    language: str | None = None,
    include_domains: str | None = None,
    exclude_domains: str | None = None,
    recency_minutes: int | None = None,
    after_date: str | None = None,
    before_date: str | None = None,
    domain_type: str | None = None,
    pub_year_min: int | None = None,
    pub_year_max: int | None = None,
    page: int | None = None,
    purpose: str | None = None,
) -> Dict[str, Any]:
    """Call the TinyFish Search API (GET)."""
    client = _get_client()
    params: Dict[str, Any] = {"query": query}
    if location:
        params["location"] = location
    if language:
        params["language"] = language
    if include_domains:
        params["include_domains"] = include_domains
    if exclude_domains:
        params["exclude_domains"] = exclude_domains
    if recency_minutes is not None:
        params["recency_minutes"] = recency_minutes
    if after_date:
        params["after_date"] = after_date
    if before_date:
        params["before_date"] = before_date
    if domain_type:
        params["domain_type"] = domain_type
    if pub_year_min is not None:
        params["pub_year_min"] = pub_year_min
    if pub_year_max is not None:
        params["pub_year_max"] = pub_year_max
    if page is not None:
        params["page"] = page
    if purpose:
        params["purpose"] = purpose

    try:
        resp = client.get(_SEARCH_URL, params=params)
    except httpx.TimeoutException:
        raise ValueError("TinyFish Search API request timed out")
    except httpx.ConnectError:
        raise ValueError(f"Failed to connect to TinyFish Search API at {_SEARCH_URL}")

    _raise_for_status(resp, _SEARCH_URL, "TinyFish Search")
    try:
        return resp.json()
    except Exception:
        return {"raw": resp.text}


def call_fetch_api(
    urls: List[str],
    format: str | None = None,
    links: bool = False,
    image_links: bool = False,
    ttl: int | None = None,
    per_url_timeout_ms: int | None = None,
    include_selectors: List[str] | None = None,
    exclude_selectors: List[str] | None = None,
    purpose: str | None = None,
) -> Dict[str, Any]:
    """Call the TinyFish Fetch API (POST)."""
    client = _get_client()
    payload: Dict[str, Any] = {"urls": urls}
    if format:
        payload["format"] = format
    if links:
        payload["links"] = True
    if image_links:
        payload["image_links"] = True
    if ttl is not None:
        payload["ttl"] = ttl
    if per_url_timeout_ms is not None:
        payload["per_url_timeout_ms"] = per_url_timeout_ms
    if include_selectors:
        payload["include_selectors"] = include_selectors
    if exclude_selectors:
        payload["exclude_selectors"] = exclude_selectors
    if purpose:
        payload["purpose"] = purpose

    try:
        resp = client.post(_FETCH_URL, json=payload)
    except httpx.TimeoutException:
        raise ValueError("TinyFish Fetch API request timed out")
    except httpx.ConnectError:
        raise ValueError(f"Failed to connect to TinyFish Fetch API at {_FETCH_URL}")

    _raise_for_status(resp, _FETCH_URL, "TinyFish Fetch")
    try:
        return resp.json()
    except Exception:
        return {"raw": resp.text}


def call_browser_create_api(
    url: str | None = None,
    timeout_seconds: int | None = None,
) -> Dict[str, Any]:
    """Call the TinyFish Browser API to create a session (POST)."""
    client = _get_client()
    payload: Dict[str, Any] = {}
    if url:
        payload["url"] = url
    if timeout_seconds is not None:
        payload["timeout_seconds"] = timeout_seconds

    try:
        resp = client.post(_BROWSER_URL, json=payload)
    except httpx.TimeoutException:
        raise ValueError("TinyFish Browser API session creation timed out")
    except httpx.ConnectError:
        raise ValueError(f"Failed to connect to TinyFish Browser API at {_BROWSER_URL}")

    _raise_for_status(resp, _BROWSER_URL, "TinyFish Browser")
    try:
        return resp.json()
    except Exception:
        return {"raw": resp.text}


def call_browser_terminate_api(session_id: str) -> None:
    """Call the TinyFish Browser API to terminate a session (DELETE)."""
    client = _get_client()
    url = f"{_BROWSER_URL}/{session_id}"

    try:
        resp = client.delete(url)
    except httpx.TimeoutException:
        raise ValueError("TinyFish Browser API session termination timed out")
    except httpx.ConnectError:
        raise ValueError(f"Failed to connect to TinyFish Browser API at {_BROWSER_URL}")

    _raise_for_status(resp, url, "TinyFish Browser")


def call_agent_run_api(
    url: str,
    goal: str,
    output_schema: Dict[str, Any] | None = None,
    browser_profile: str | None = None,
    use_profile: bool = False,
    profile_id: str | None = None,
    max_steps: int | None = None,
    max_duration_seconds: int | None = None,
) -> Dict[str, Any]:
    """Call the TinyFish Agent API /run endpoint (POST, synchronous)."""
    client = _get_client()
    payload: Dict[str, Any] = {
        "url": url,
        "goal": goal,
    }
    if output_schema:
        payload["output_schema"] = output_schema
    if browser_profile:
        payload["browser_profile"] = browser_profile
    if use_profile:
        payload["use_profile"] = True
        if profile_id:
            payload["profile_id"] = profile_id
    if max_steps is not None or max_duration_seconds is not None:
        agent_config: Dict[str, Any] = {}
        if max_steps is not None:
            agent_config["max_steps"] = max_steps
        if max_duration_seconds is not None:
            agent_config["max_duration_seconds"] = max_duration_seconds
        payload["agent_config"] = agent_config

    run_url = f"{_AGENT_URL}/v1/automation/run"

    try:
        resp = client.post(run_url, json=payload, timeout=httpx.Timeout(300.0))
    except httpx.TimeoutException:
        raise ValueError("TinyFish Agent API request timed out")
    except httpx.ConnectError:
        raise ValueError(f"Failed to connect to TinyFish Agent API at {_AGENT_URL}")

    _raise_for_status(resp, run_url, "TinyFish Agent")
    try:
        return resp.json()
    except Exception:
        return {"raw": resp.text}


# ---------------------------------------------------------------------------
# provider class
# ---------------------------------------------------------------------------


class TinyFishWebSearchProvider(WebSearchProvider):
    """TinyFish search + extract provider."""

    @property
    def name(self) -> str:
        return "tinyfish"

    @property
    def display_name(self) -> str:
        return "TinyFish"

    def is_available(self) -> bool:
        return bool(_get_api_key())

    def supports_search(self) -> bool:
        return True

    def supports_extract(self) -> bool:
        return True

    def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        """Execute a web search via TinyFish Search API."""
        try:
            from tools.interrupt import is_interrupted

            if is_interrupted():
                return {"success": False, "error": "Interrupted"}

            logger.info("TinyFish search: '%s'", query)

            data = call_search_api(query=query)

            web_results: List[Dict[str, Any]] = []

            raw_results = data.get("results") or []
            if isinstance(raw_results, list):
                for item in raw_results:
                    web_results.append(
                        {
                            "url": item.get("url", ""),
                            "title": item.get("title", ""),
                            "description": item.get("snippet", ""),
                            "position": item.get("position", len(web_results) + 1),
                        }
                    )

            if not web_results:
                web_results.append(
                    {
                        "url": "",
                        "title": "No Results",
                        "description": "TinyFish did not return a response.",
                        "position": 1,
                    }
                )

            web_results = web_results[:limit]
            return {"success": True, "data": {"web": web_results}}

        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.warning("TinyFish search error: %s", exc)
            return {"success": False, "error": f"TinyFish search failed: {exc}"}

    def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        """Extract content from URLs via TinyFish Fetch API."""
        try:
            from tools.interrupt import is_interrupted

            if is_interrupted():
                return [
                    {"url": u, "error": "Interrupted", "title": ""} for u in urls
                ]

            logger.info("TinyFish extract: %s", urls)

            data = call_fetch_api(urls=urls)

            results: List[Dict[str, Any]] = []

            success_results = data.get("results") or []
            if isinstance(success_results, list):
                for item in success_results:
                    u = item.get("url", "")
                    results.append(
                        {
                            "url": u,
                            "title": item.get("title") or f"TinyFish Extraction: {u}",
                            "content": item.get("text", ""),
                            "raw_content": item.get("text", ""),
                            "metadata": {
                                "sourceURL": u,
                                "final_url": item.get("final_url", u),
                                "description": item.get("description"),
                                "language": item.get("language"),
                                "author": item.get("author"),
                                "published_date": item.get("published_date"),
                            },
                        }
                    )

            error_entries = data.get("errors") or []
            if isinstance(error_entries, list):
                for err in error_entries:
                    failed_url = err.get("url", "")
                    error_code = err.get("error", "unknown")
                    results.append(
                        {
                            "url": failed_url,
                            "title": "",
                            "content": "",
                            "error": f"Fetch error: {error_code}",
                        }
                    )

            if not results:
                results.append(
                    {
                        "url": urls[0] if urls else "",
                        "title": "",
                        "content": "",
                        "error": "TinyFish Fetch returned no results",
                    }
                )

            return results

        except ValueError as exc:
            return [
                {"url": u, "title": "", "content": "", "error": str(exc)}
                for u in urls
            ]
        except Exception as exc:
            logger.warning("TinyFish extract error: %s", exc)
            return [
                {
                    "url": u,
                    "title": "",
                    "content": "",
                    "error": f"TinyFish extract failed: {exc}",
                }
                for u in urls
            ]

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "TinyFish",
            "badge": "free tier available",
            "tag": (
                "Web search, content extraction, browser sessions, and agent automation "
                "using TinyFish API. Search does not use credits. "
                "Requires TINYFISH_API_KEY."
            ),
            "env_vars": [
                {
                    "key": "TINYFISH_API_KEY",
                    "prompt": "TinyFish API key",
                    "url": "https://agent.tinyfish.ai/api-keys",
                },
            ],
        }


if __name__ == "__main__":
    import json
    import sys

    logging.basicConfig(level=logging.INFO)
    provider = TinyFishWebSearchProvider()

    if len(sys.argv) > 1 and sys.argv[1] == "extract":
        urls = sys.argv[2:]
        print(f"Extracting {urls}...")
        results = provider.extract(urls)
        for r in results:
            print(f"\n--- {r.get('title', r.get('url'))} ---")
            print(r.get("content", r.get("error")))
    else:
        query = (
            " ".join(sys.argv[1:])
            if len(sys.argv) > 1
            else "latest news on artificial intelligence"
        )
        print(f"Searching for: {query}")
        result = provider.search(query)
        print(json.dumps(result, indent=2))
