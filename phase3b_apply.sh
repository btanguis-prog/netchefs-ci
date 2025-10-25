set -euo pipefail
cd ~/Projects/netchefs-ci
python - <<'PY'
import pathlib, textwrap
root=pathlib.Path(".")

def w(p,s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(s).lstrip(), encoding="utf-8")

# Robust HTTP fetcher (UA + retries + backoff)
w(root/"netchefs/ingestion/fetchers/http_fetcher.py", """
from __future__ import annotations
import asyncio, random
import httpx

DEFAULT_UA = "NetChefsBot/0.1 (+https://netchefs.local; contact=ops@netchefs.local)"
DEFAULT_TIMEOUT = 20

async def fetch_url(url: str, timeout: int = DEFAULT_TIMEOUT, headers: dict | None = None, max_retries: int = 3):
    headers = {"User-Agent": DEFAULT_UA, **(headers or {})}
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        last_exc = None
        for attempt in range(max_retries):
            try:
                resp = await client.get(url, headers=headers)
                # treat 429/5xx as retryable
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError("retryable status", request=resp.request, response=resp)
                return resp
            except Exception as e:
                last_exc = e
                await asyncio.sleep(min(1.0 * (2 ** attempt) + random.random()*0.5, 8.0))
        if last_exc:
            raise last_exc
""")

# Simple sitemap parser
w(root/"netchefs/ingestion/sitemap.py", """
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
""")

# Extend CLI with sitemap ingest and auto-parse on store
cli_path = root/"netchefs/cli.py"
cli = cli_path.read_text(encoding="utf-8")
if "ingest_sitemap" not in cli:
    cli = cli.replace("from .ingestion.crawler import fetch_and_fingerprint, crawl_site",
                      "from .ingestion.crawler import fetch_and_fingerprint, crawl_site\nfrom .ingestion.sitemap import parse_sitemap_urls\nfrom .ingestion.html_to_recipe import parse_html_document_bytes")
    cli += """
@app.command()
def ingest_sitemap(sitemap_url: str, source_name: str, max_urls: int = 50, parse: bool = True):
    urls = parse_sitemap_urls(sitemap_url, limit=max_urls)
    typer.echo(f"found {len(urls)} urls from sitemap")
    with SessionLocal() as db:
        src = upsert_source(db, name=source_name, type=models.SourceType.WEBSITE, base_url=sitemap_url)
    created = 0
    parsed = 0
    for u in urls:
        try:
            meta = asyncio.run(fetch_and_fingerprint(u, timeout=settings.request_timeout_seconds, headers={"User-Agent": settings.user_agent}))
        except Exception:
            continue
        with SessionLocal() as db:
            doc = store_document(db, src.id, meta["final_url"], meta["content_type"], meta["status"], meta["fingerprint"], meta["content"])
            created += 1
            ctype = (meta.get("content_type") or "")
            if parse and "html" in ctype and doc.raw_path:
                from pathlib import Path
                b = Path(doc.raw_path).read_bytes()
                parsed += parse_html_document_bytes(db, src_doc_id=doc.id, html_bytes=b)
    typer.echo(f"stored {created} docs; parsed {parsed} recipes")
"""
    (root/"netchefs/cli.py").write_text(cli, encoding="utf-8")

print("Phase 3b applied")
PY
