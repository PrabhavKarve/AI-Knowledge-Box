import asyncio
import ipaddress
import socket
import os

import aiohttp
from fastapi import HTTPException
from yarl import URL


def public_ip(host):
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_global and not ip.is_multicast and not getattr(ip, "ipv4_mapped", None)


class PublicResolver(aiohttp.ThreadedResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        records = await super().resolve(host, port, family)
        if not records or not all(public_ip(record["host"]) for record in records):
            raise OSError("Non-public destination")
        return records


def request_headers(url):
    identity = "FolioKnowledgeInbox/1.0 (user-requested article import)"
    host = (url.raw_host or "").lower()
    contact = os.getenv("WIKIPEDIA_CONTACT", "").strip()
    if contact and (host == "wikipedia.org" or host.endswith(".wikipedia.org")):
        identity = f"FolioKnowledgeInbox/1.0 ({contact})"
    return {"User-Agent": f"{identity} aiohttp/{aiohttp.__version__}",
            "Accept": "text/html, application/xhtml+xml, text/plain",
            "Accept-Encoding": "identity"}


async def fetch(address):
    connector = aiohttp.TCPConnector(resolver=PublicResolver())
    async with aiohttp.ClientSession(connector=connector, auto_decompress=False) as client:
        url = URL(address)
        for _ in range(5):
            host = url.raw_host
            if (url.scheme not in ("http", "https") or not host or url.user is not None
                    or url.port not in (80, 443) or "%" in host
                    or (aiohttp.helpers.is_ip_address(host) and not public_ip(host))):
                raise HTTPException(422, "Use a public HTTP or HTTPS URL.")
            async with client.get(url, headers=request_headers(url), allow_redirects=False) as response:
                if response.status in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                    url = url.join(URL(response.headers["Location"]))
                    continue
                if response.status == 403:
                    raise HTTPException(502, "Website denied the import (HTTP 403). You can paste the article text into a note.")
                if response.status != 200:
                    raise HTTPException(502, f"Website returned HTTP {response.status}.")
                if response.content_type not in ("text/html", "text/plain", "application/xhtml+xml"):
                    raise HTTPException(415, "Only HTML and plain text are supported.")
                data = bytearray()
                async for part in response.content.iter_chunked(65536):
                    data.extend(part)
                    if len(data) > 8_000_000:
                        raise HTTPException(413, "Page exceeds 8 MB.")
                return bytes(data), response.content_type
    raise HTTPException(502, "Too many redirects.")


async def extract_page(address):
    try:
        data, kind = await asyncio.wait_for(fetch(address), 15)
    except (aiohttp.ClientError, ValueError, OSError, asyncio.TimeoutError):
        raise HTTPException(422, "Could not load this public URL. Check the address and try again.")
    if kind == "text/plain":
        return data.decode("utf-8", errors="replace").strip()
    try:
        from trafilatura import extract
    except ImportError:
        raise HTTPException(503, "Install Trafilatura to import HTML.")
    return (await asyncio.to_thread(extract, data, include_comments=False) or "").strip()
