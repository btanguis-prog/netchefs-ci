from __future__ import annotations
import asyncio, re, urllib.parse
from typing import Iterable, AsyncIterator, Optional
import httpx
from bs4 import BeautifulSoup
from .fetchers.http_fetcher import fetch_url
from ..utils.hash import sha256_bytes

ABS_URL_RE = re.compile(r"^https?://", re.I)

def normalize_url(base: str, href: str) -> Optional[str]:
    href = (href or "").strip()
    if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
        return None
    if ABS_URL_RE.search(href):
        return href
    return urllib.parse.urljoin(base, href)

async def extract_links(url: str, content: bytes, content_type: str | None) -> list[str]:
    if content_type and "html" not in content_type.lower():
        return []
    try:
        soup = BeautifulSoup(content, "lxml")
        links = []
        for a in soup.select("a[href]"):
            u = normalize_url(url, a.get("href"))
            if u: links.append(u)
        # de-dup
        seen, uniq = set(), []
        for u in links:
            if u not in seen:
                seen.add(u); uniq.append(u)
        return uniq
    except Exception:
        return []

async def fetch_and_fingerprint(url: str, timeout: int = 20, headers: dict | None = None):
    resp = await fetch_url(url, timeout=timeout, headers=headers)
    body = resp.content
    fp = sha256_bytes(body)
    ctype = resp.headers.get("content-type","").split(";")[0].strip().lower()
    return {"status": resp.status_code, "content": body, "content_type": ctype, "fingerprint": fp, "final_url": str(resp.url)}

async def crawl_site(seed: str, same_host: bool = True, max_pages: int = 30) -> list[str]:
    # Minimal polite crawler: breadth-first within same host
    parsed_seed = urllib.parse.urlparse(seed)
    host = parsed_seed.netloc
    q: list[str] = [seed]
    seen = set([seed])
    out = []
    while q and len(out) < max_pages:
        url = q.pop(0)
        try:
            meta = await fetch_and_fingerprint(url)
        except Exception:
            continue
        out.append(url)
        links = await extract_links(url, meta["content"], meta["content_type"])
        for l in links:
            if l in seen: continue
            if same_host and urllib.parse.urlparse(l).netloc != host: continue
            seen.add(l); q.append(l)
    return out
