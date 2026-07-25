"""TinyFish web search + extract + browser + agent plugin for Hermes.

Backed by the TinyFish API using ``httpx``.

Activates when ``web.search_backend: tinyfish``, ``web.extract_backend: tinyfish``,
or ``web.backend: tinyfish`` is set in ``config.yaml`` and
``TINYFISH_API_KEY`` is configured.
"""

from __future__ import annotations

from hermes_tinyfish_web_search.provider import TinyFishWebSearchProvider
from hermes_tinyfish_web_search.tools import register_tools


def register(ctx) -> None:
    """Register the TinyFish provider and tools with the Hermes plugin context."""
    ctx.register_web_search_provider(TinyFishWebSearchProvider())
    register_tools(ctx)
