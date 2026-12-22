import logging
from urllib.parse import urlsplit

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
MAX_WEB_RESULTS = 5
MAX_WEB_EXCERPT_CHARS = 1000


class WebSearchError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        self.status_code = status_code
        super().__init__(message)


class TavilySearchService:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key if api_key is not None else get_settings().tavily_api_key

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    async def search(self, query: str) -> list[dict[str, str | None]]:
        if not self.is_configured:
            raise WebSearchError(
                "Web search is not configured. Set TAVILY_API_KEY in the backend environment.",
                status_code=503,
            )

        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": MAX_WEB_RESULTS,
            "include_answer": False,
            "include_raw_content": False,
            "include_published_date": True,
            "topic": "general",
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(TAVILY_SEARCH_URL, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise WebSearchError(
                "Web search timed out. Please try again.",
                status_code=504,
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 429:
                raise WebSearchError(
                    "The web-search provider rate limit was reached. Please try again later.",
                    status_code=429,
                ) from exc
            if status in {401, 403}:
                raise WebSearchError(
                    "The web-search provider rejected its API key. Check TAVILY_API_KEY.",
                    status_code=503,
                ) from exc
            logger.warning("Tavily search request failed with HTTP %s.", status)
            raise WebSearchError(
                "The web-search provider could not complete this request.",
                status_code=502,
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("Tavily search request could not be completed.")
            raise WebSearchError(
                "The web-search provider could not be reached. Please try again.",
                status_code=502,
            ) from exc
        except ValueError as exc:
            raise WebSearchError(
                "The web-search provider returned an invalid response.",
                status_code=502,
            ) from exc

        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise WebSearchError("The web-search provider returned an invalid response.")

        evidence = []
        for result in results[:MAX_WEB_RESULTS]:
            if not isinstance(result, dict):
                continue
            title = result.get("title")
            url = result.get("url")
            content = result.get("content")
            if (
                not isinstance(title, str)
                or not title.strip()
                or not isinstance(url, str)
                or len(url) > 2048
                or not self._is_http_url(url)
                or not isinstance(content, str)
                or not content.strip()
            ):
                continue
            published_at = result.get("published_date")
            evidence.append(
                {
                    "id": f"web-search-{len(evidence) + 1}",
                    "kind": "web-search-result",
                    "title": title.strip()[:200],
                    "url": url,
                    "excerpt": " ".join(content.split())[:MAX_WEB_EXCERPT_CHARS],
                    "published_at": published_at[:80] if isinstance(published_at, str) else None,
                }
            )
        return evidence

    @staticmethod
    def _is_http_url(url: str) -> bool:
        try:
            parsed = urlsplit(url)
        except ValueError:
            return False
        return (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
