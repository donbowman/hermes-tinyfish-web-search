"""TinyFish API tools for Hermes.

Exposes the full TinyFish API surface as discrete tools the agent can call
by name, independent of the web_search / web_extract provider pipeline.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

TOOLSET = "tinyfish"

_SEARCH_SCHEMA_BASE: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "Search query string",
        },
        "location": {
            "type": "string",
            "description": "Country code for geo-targeted results (e.g. US, GB, FR, DE)",
        },
        "language": {
            "type": "string",
            "description": "Language code for result language (e.g. en, fr, de)",
        },
        "include_domains": {
            "type": "string",
            "description": "Comma-separated list of domains to restrict results to (e.g. github.com,arxiv.org)",
        },
        "exclude_domains": {
            "type": "string",
            "description": "Comma-separated list of domains to exclude from results (e.g. pinterest.com,quora.com)",
        },
        "recency_minutes": {
            "type": "integer",
            "description": "Freshness window in minutes (1 to 5256000). Do not combine with after_date/before_date",
        },
        "after_date": {
            "type": "string",
            "description": "Lower date bound in YYYY-MM-DD format",
        },
        "before_date": {
            "type": "string",
            "description": "Upper date bound in YYYY-MM-DD format",
        },
        "domain_type": {
            "type": "string",
            "enum": ["web", "news", "research_paper"],
            "description": "Type of search: web (default), news, or research_paper",
        },
        "pub_year_min": {
            "type": "integer",
            "description": "Lower publication-year bound for research_paper domain_type",
        },
        "pub_year_max": {
            "type": "integer",
            "description": "Upper publication-year bound for research_paper domain_type",
        },
        "page": {
            "type": "integer",
            "description": "Page number for pagination, starting from 0",
        },
        "purpose": {
            "type": "string",
            "description": "Optional short statement of why you are searching (max 2000 chars)",
        },
    },
    "required": ["query"],
}

_EXTRACT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "url": {
            "type": "string",
            "description": "URL to extract content from",
        },
        "format": {
            "type": "string",
            "enum": ["html", "markdown", "json"],
            "description": "Output format: markdown (default), html, or json document tree",
        },
        "links": {
            "type": "boolean",
            "description": "When true, include all extracted <a href> URLs",
        },
        "image_links": {
            "type": "boolean",
            "description": "When true, include all extracted <img src> URLs",
        },
        "ttl": {
            "type": "integer",
            "description": "Cache freshness in seconds. 0 for live fetch. Omit to accept any cached entry",
        },
        "per_url_timeout_ms": {
            "type": "integer",
            "description": "Per-URL timeout in milliseconds (1-110000)",
        },
        "include_selectors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "CSS selectors to scope extraction to matching elements (max 20)",
        },
        "exclude_selectors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "CSS selectors to remove before extraction (max 20)",
        },
        "purpose": {
            "type": "string",
            "description": "Optional short statement of why you are fetching (max 2000 chars)",
        },
    },
    "required": ["url"],
}

_BATCH_EXTRACT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "urls": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of URLs to extract content from (max 10)",
        },
        "format": {
            "type": "string",
            "enum": ["html", "markdown", "json"],
            "description": "Output format: markdown (default), html, or json document tree",
        },
        "links": {
            "type": "boolean",
            "description": "When true, include all extracted <a href> URLs",
        },
        "image_links": {
            "type": "boolean",
            "description": "When true, include all extracted <img src> URLs",
        },
        "ttl": {
            "type": "integer",
            "description": "Cache freshness in seconds. 0 for live fetch. Omit to accept any cached entry",
        },
        "per_url_timeout_ms": {
            "type": "integer",
            "description": "Per-URL timeout in milliseconds (1-110000)",
        },
        "include_selectors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "CSS selectors to scope extraction to matching elements (max 20)",
        },
        "exclude_selectors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "CSS selectors to remove before extraction (max 20)",
        },
        "purpose": {
            "type": "string",
            "description": "Optional short statement of why you are fetching (max 2000 chars)",
        },
    },
    "required": ["urls"],
}

_BROWSER_CREATE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "url": {
            "type": "string",
            "description": "Target URL to navigate to on startup. Omit for about:blank",
        },
        "timeout_seconds": {
            "type": "integer",
            "description": "Inactivity timeout in seconds (5-86400). Defaults to plan maximum",
        },
    },
}

_BROWSER_TERMINATE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "session_id": {
            "type": "string",
            "description": "The session_id returned when the browser session was created",
        },
    },
    "required": ["session_id"],
}

_AGENT_AUTOMATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "url": {
            "type": "string",
            "description": "Target website URL to automate",
        },
        "goal": {
            "type": "string",
            "description": "Natural-language instruction for the automation (e.g. 'Find the pricing page and extract all plan details')",
        },
        "browser_profile": {
            "type": "string",
            "enum": ["lite", "stealth"],
            "description": "Browser profile: lite (default) or stealth",
        },
        "use_profile": {
            "type": "boolean",
            "description": "Use the default saved browser context profile for this run",
        },
        "max_steps": {
            "type": "integer",
            "description": "Optional run step limit from 1 to 500",
        },
        "max_duration_seconds": {
            "type": "integer",
            "description": "Maximum wall-clock seconds before the agent stops",
        },
    },
    "required": ["url", "goal"],
}


def _check_available() -> bool:
    return bool(os.getenv("TINYFISH_API_KEY", "").strip())


def _make_schema(name: str, desc: str, params: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": name,
        "description": desc,
        "parameters": params,
    }


# ---------------------------------------------------------------------------
# schemas
# ---------------------------------------------------------------------------

SEARCH_SCHEMA = _make_schema(
    "web_search_tinyfish",
    "Search the web using TinyFish Search API — returns ranked results with titles, snippets, and URLs. Supports geo-targeting, date filters, news, and academic papers.",
    _SEARCH_SCHEMA_BASE,
)

EXTRACT_SINGLE_SCHEMA = _make_schema(
    "web_extract_tinyfish",
    "Extract clean page content from a single URL using TinyFish Fetch API. Returns text in markdown/html/json format with metadata.",
    _EXTRACT_SCHEMA,
)

EXTRACT_BATCH_SCHEMA = _make_schema(
    "web_extract_batch_tinyfish",
    "Extract clean page content from multiple URLs (up to 10) in a single request using TinyFish Fetch API.",
    _BATCH_EXTRACT_SCHEMA,
)

BROWSER_CREATE_SCHEMA = _make_schema(
    "browser_create_session_tinyfish",
    "Create a remote browser session via TinyFish Browser API. Returns a session_id and CDP WebSocket URL for Playwright/Puppeteer control.",
    _BROWSER_CREATE_SCHEMA,
)

BROWSER_TERMINATE_SCHEMA = _make_schema(
    "browser_terminate_session_tinyfish",
    "Terminate a TinyFish browser session by session_id.",
    _BROWSER_TERMINATE_SCHEMA,
)

AGENT_SCHEMA = _make_schema(
    "agent_automation_tinyfish",
    "Run goal-based browser automation on a website using TinyFish Agent API. Describe what to do in natural language.",
    _AGENT_AUTOMATION_SCHEMA,
)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------


def _handle_search(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import call_search_api

    query = args.get("query", "")
    if not query:
        return json.dumps({"error": "query is required"})

    try:
        data = call_search_api(
            query=query,
            location=args.get("location"),
            language=args.get("language"),
            include_domains=args.get("include_domains"),
            exclude_domains=args.get("exclude_domains"),
            recency_minutes=args.get("recency_minutes"),
            after_date=args.get("after_date"),
            before_date=args.get("before_date"),
            domain_type=args.get("domain_type"),
            pub_year_min=args.get("pub_year_min"),
            pub_year_max=args.get("pub_year_max"),
            page=args.get("page"),
            purpose=args.get("purpose"),
        )
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish search failed")
        return json.dumps({"error": str(exc)})

    results: List[Dict[str, Any]] = []
    raw_results = data.get("results") or []
    if isinstance(raw_results, list):
        for item in raw_results:
            entry: Dict[str, Any] = {
                "url": item.get("url", ""),
                "title": item.get("title", ""),
                "snippet": item.get("snippet", ""),
                "position": item.get("position"),
                "site_name": item.get("site_name"),
            }
            if item.get("date"):
                entry["date"] = item["date"]
            if item.get("publisher"):
                entry["publisher"] = item["publisher"]
            if item.get("authors"):
                entry["authors"] = item["authors"]
            if item.get("venue"):
                entry["venue"] = item["venue"]
            if item.get("year"):
                entry["year"] = item["year"]
            if item.get("cited_by_count") is not None:
                entry["cited_by_count"] = item["cited_by_count"]
            results.append(entry)

    return json.dumps(
        {
            "query": data.get("query", query),
            "total_results": data.get("total_results", len(results)),
            "page": data.get("page", 0),
            "results": results,
        }
    )


def _handle_extract_single(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import call_fetch_api

    url = args.get("url", "")
    if not url:
        return json.dumps({"error": "url is required"})

    try:
        data = call_fetch_api(
            urls=[url],
            format=args.get("format"),
            links=bool(args.get("links")),
            image_links=bool(args.get("image_links")),
            ttl=args.get("ttl"),
            per_url_timeout_ms=args.get("per_url_timeout_ms"),
            include_selectors=args.get("include_selectors"),
            exclude_selectors=args.get("exclude_selectors"),
            purpose=args.get("purpose"),
        )
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish extract failed")
        return json.dumps({"error": str(exc)})

    results = data.get("results") or []
    errors = data.get("errors") or []

    output: Dict[str, Any] = {"results": [], "errors": []}

    for item in results:
        output["results"].append(
            {
                "url": item.get("url"),
                "final_url": item.get("final_url"),
                "title": item.get("title"),
                "description": item.get("description"),
                "language": item.get("language"),
                "author": item.get("author"),
                "published_date": item.get("published_date"),
                "text": item.get("text"),
                "links": item.get("links"),
                "image_links": item.get("image_links"),
                "format": item.get("format"),
                "latency_ms": item.get("latency_ms"),
            }
        )

    for err in errors:
        output["errors"].append(
            {
                "url": err.get("url"),
                "error": err.get("error"),
                "status": err.get("status"),
            }
        )

    return json.dumps(output)


def _handle_extract_batch(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import call_fetch_api

    urls = args.get("urls", [])
    if not urls:
        return json.dumps({"error": "urls list is required"})
    if not isinstance(urls, list):
        return json.dumps({"error": "urls must be a list of strings"})

    try:
        data = call_fetch_api(
            urls=urls,
            format=args.get("format"),
            links=bool(args.get("links")),
            image_links=bool(args.get("image_links")),
            ttl=args.get("ttl"),
            per_url_timeout_ms=args.get("per_url_timeout_ms"),
            include_selectors=args.get("include_selectors"),
            exclude_selectors=args.get("exclude_selectors"),
            purpose=args.get("purpose"),
        )
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish batch extract failed")
        return json.dumps({"error": str(exc)})

    return json.dumps(data)


def _handle_browser_create(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import (
        call_browser_create_api,
    )

    try:
        data = call_browser_create_api(
            url=args.get("url"),
            timeout_seconds=args.get("timeout_seconds"),
        )
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish browser session creation failed")
        return json.dumps({"error": str(exc)})

    return json.dumps(
        {
            "session_id": data.get("session_id"),
            "cdp_url": data.get("cdp_url"),
            "base_url": data.get("base_url"),
        }
    )


def _handle_browser_terminate(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import (
        call_browser_terminate_api,
    )

    session_id = args.get("session_id", "")
    if not session_id:
        return json.dumps({"error": "session_id is required"})

    try:
        call_browser_terminate_api(session_id=session_id)
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish browser session termination failed")
        return json.dumps({"error": str(exc)})

    return json.dumps({"session_id": session_id, "terminated": True})


def _handle_agent(args: Dict[str, Any]) -> str:
    from hermes_tinyfish_web_search.provider import call_agent_run_api

    url = args.get("url", "")
    goal = args.get("goal", "")
    if not url or not goal:
        return json.dumps({"error": "url and goal are required"})

    try:
        data = call_agent_run_api(
            url=url,
            goal=goal,
            browser_profile=args.get("browser_profile"),
            use_profile=bool(args.get("use_profile")),
            max_steps=args.get("max_steps"),
            max_duration_seconds=args.get("max_duration_seconds"),
        )
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:
        logger.exception("TinyFish agent automation failed")
        return json.dumps({"error": str(exc)})

    return json.dumps(
        {
            "run_id": data.get("run_id"),
            "status": data.get("status"),
            "started_at": data.get("started_at"),
            "finished_at": data.get("finished_at"),
            "num_of_steps": data.get("num_of_steps"),
            "result": data.get("result"),
            "error": data.get("error"),
        }
    )


# ---------------------------------------------------------------------------
# registration table
# ---------------------------------------------------------------------------

_TOOLS: List[Dict[str, Any]] = [
    {"schema": SEARCH_SCHEMA, "handler": _handle_search},
    {"schema": EXTRACT_SINGLE_SCHEMA, "handler": _handle_extract_single},
    {"schema": EXTRACT_BATCH_SCHEMA, "handler": _handle_extract_batch},
    {"schema": BROWSER_CREATE_SCHEMA, "handler": _handle_browser_create},
    {"schema": BROWSER_TERMINATE_SCHEMA, "handler": _handle_browser_terminate},
    {"schema": AGENT_SCHEMA, "handler": _handle_agent},
]


def register_tools(ctx) -> None:
    """Register all TinyFish tools via the plugin context."""
    for entry in _TOOLS:
        schema = entry["schema"]
        handler = entry["handler"]
        ctx.register_tool(
            name=schema["name"],
            toolset=TOOLSET,
            schema=schema,
            handler=lambda args, h=handler, **kw: h(args),
            check_fn=_check_available,
            requires_env=["TINYFISH_API_KEY"],
            description=schema["description"],
        )
    logger.debug("Registered %d TinyFish tools", len(_TOOLS))
