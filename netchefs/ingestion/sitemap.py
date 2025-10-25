from __future__ import annotations
from typing import List
from xml.etree import ElementTree as ET
import io, gzip, httpx

def _fetch_bytes(url: str) -> bytes:
    r = httpx.get(url, follow_redirects=True, timeout=20)
    r.raise_for_status()
    data = r.content
    if url.endswith(".gz"):
        try:
            data = gzip.decompress(data)
        except Exception:
            pass
    return data

def parse_sitemap_urls(url: str, limit: int = 200) -> List[str]:
    data = _fetch_bytes(url)
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls: List[str] = []
    for loc in root.findall(".//sm:url/sm:loc", ns):
        if loc.text:
            urls.append(loc.text.strip())
            if len(urls) >= limit: break
    # sitemap index support (optional shallow)
    if not urls:
        for loc in root.findall(".//sm:sitemap/sm:loc", ns):
            if loc.text:
                try:
                    urls.extend(parse_sitemap_urls(loc.text.strip(), limit=max(0, limit-len(urls))))
                except Exception:
                    pass
                if len(urls) >= limit: break
    return urls[:limit]
