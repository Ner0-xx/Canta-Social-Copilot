import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 5
MAX_SOURCE_BYTES = 2_000_000
ALLOWED_PORTS = {80, 443}
RSS_CONTENT_TYPES = {
    "application/atom+xml",
    "application/rss+xml",
    "application/xml",
    "text/plain",
    "text/xml",
}


def validate_public_http_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public HTTP or HTTPS source URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("Source URLs must not contain embedded credentials.")
    try:
        address = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Source URLs must not use a private or reserved IP address.")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("The source URL has an invalid port.") from exc
    if port not in ALLOWED_PORTS:
        raise ValueError("Source URLs may use only standard HTTP or HTTPS ports.")


async def _ensure_public_destination(url: str) -> None:
    validate_public_http_url(url)
    parsed = urlsplit(url)
    host = parsed.hostname
    assert host is not None
    try:
        literal_ip = ipaddress.ip_address(host)
        addresses = [literal_ip]
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            results = await asyncio.to_thread(
                socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM
            )
        except OSError as exc:
            raise ValueError("The source hostname could not be resolved.") from exc
        addresses = [ipaddress.ip_address(result[4][0]) for result in results]
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Source URLs must resolve only to public IP addresses.")


async def fetch_limited_text(
    url: str, *, accepted_content_types: set[str], max_bytes: int = MAX_SOURCE_BYTES
) -> tuple[str, str]:
    headers = {
        "User-Agent": "CantaSocialCopilot/1.0",
        "Accept": ", ".join(sorted(accepted_content_types)),
    }
    current_url = url
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
        for redirect_count in range(MAX_REDIRECTS + 1):
            await _ensure_public_destination(current_url)
            async with client.stream("GET", current_url, headers=headers) as response:
                if response.is_redirect:
                    if redirect_count == MAX_REDIRECTS:
                        raise ValueError("The source redirected too many times.")
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("The source returned an invalid redirect.")
                    current_url = urljoin(current_url, location)
                    continue
                response.raise_for_status()
                content_type = (
                    response.headers.get("content-type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                )
                if content_type not in accepted_content_types:
                    raise ValueError(
                        f"Unsupported source content type: {content_type or 'unknown'}."
                    )

                chunks = []
                total_bytes = 0
                async for chunk in response.aiter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise ValueError("The source response exceeds the allowed size.")
                    chunks.append(chunk)
                return b"".join(chunks).decode(response.encoding or "utf-8", errors="replace"), str(
                    response.url
                )
    raise ValueError("The source could not be fetched.")
