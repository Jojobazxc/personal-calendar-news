import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from app.news.normalize import canonical_url, parse_feed, utc_now


async def public_host(host: str, port: int):
    addresses = await asyncio.to_thread(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("unsafe_destination")


async def fetch_source(client, source, settings, resolver=public_host):
    headers = {
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.1",
        "Accept-Encoding": "identity",
        "User-Agent": "PersonalJournalRSS/1.0",
    }
    if source.etag:
        headers["If-None-Match"] = source.etag
    if source.last_modified:
        headers["If-Modified-Since"] = source.last_modified
    original = urlsplit(source.feed_url)
    hosts = {original.hostname, original.hostname.removeprefix("www.")}
    hosts.add("www." + original.hostname.removeprefix("www."))
    url = source.feed_url
    async with asyncio.timeout(settings.news_timeout_seconds):
        for hop in range(4):
            parsed = urlsplit(canonical_url(url))
            if (
                parsed.hostname not in hosts
                or parsed.port not in {None, 80, 443}
                or (original.scheme == "https" and parsed.scheme != "https")
            ):
                raise ValueError("unsafe_redirect")
            await resolver(
                parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
            async with client.stream(
                "GET", url, headers=headers, follow_redirects=False
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    if hop == 3 or not response.headers.get("location"):
                        raise ValueError("too_many_redirects")
                    url = str(response.url.join(response.headers["location"]))
                    continue
                response.raise_for_status() if response.status_code != 304 else None
                validators = {}
                for key, maximum in [("etag", 1024), ("last-modified", 256)]:
                    value = response.headers.get(key)
                    validators[key.replace("-", "_")] = (
                        value
                        if value
                        and len(value) <= maximum
                        and "\r" not in value
                        and "\n" not in value
                        else None
                    )
                if response.status_code == 304:
                    return None, validators
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("unsupported_encoding")
                if (
                    int(response.headers.get("content-length", "0"))
                    > settings.news_max_response_bytes
                ):
                    raise ValueError("response_too_large")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > settings.news_max_response_bytes:
                        raise ValueError("response_too_large")
                return parse_feed(bytes(body), utc_now(), settings.news_max_feed_items), validators
    raise httpx.RequestError("redirect_failed")
