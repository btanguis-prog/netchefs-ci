set -euo pipefail
cd ~/Projects/netchefs-ci

mkdir -p data/raw
git rev-parse --is-inside-work-tree >/dev/null 2>&1 && echo "data/" >> .gitignore || true

python - <<'PY'
import pathlib, textwrap
root = pathlib.Path(".")
def w(p,s): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(textwrap.dedent(s).lstrip(), encoding="utf-8")

# utils/hash.py
w(root/"netchefs/utils/hash.py", """
import hashlib
def sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256(); h.update(b); return h.hexdigest()
""")

# utils/fs.py
w(root/"netchefs/utils/fs.py", """
from pathlib import Path
def ensure_dir(p: str | Path) -> Path:
    p = Path(p); p.mkdir(parents=True, exist_ok=True); return p
""")

# ingestion/crawler.py
w(root/"netchefs/ingestion/crawler.py", """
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
""")

# ingestion/parsers/html_parser.py
w(root/"netchefs/ingestion/parsers/html_parser.py", """
from __future__ import annotations
import trafilatura
from typing import TypedDict

class HtmlExtract(TypedDict, total=False):
    text: str

def extract_clean_text(html_bytes: bytes, url: str | None = None) -> HtmlExtract:
    try:
        res = trafilatura.extract(html_bytes, include_links=False, url=url, favor_recall=True, output="txt")
        return {"text": res or ""}
    except Exception:
        return {"text": ""}
""")

# ingestion/parsers/pdf_parser.py
w(root/"netchefs/ingestion/parsers/pdf_parser.py", """
from __future__ import annotations
import io
import pdfplumber

def extract_pdf_text(pdf_bytes: bytes) -> str:
    try:
        out = []
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                out.append(t)
        return "\\n".join(out)
    except Exception:
        return ""
""")

# ingestion/persist.py
w(root/"netchefs/ingestion/persist.py", """
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.orm import Session
from ..db import models
from ..utils.fs import ensure_dir

RAW_DIR = Path("data/raw")

def upsert_source(db: Session, name: str, type: models.SourceType, base_url: str | None):
    src = db.query(models.Source).filter(models.Source.name == name).one_or_none()
    if not src:
        src = models.Source(name=name, type=type, base_url=base_url, is_enabled=True)
        db.add(src); db.commit(); db.refresh(src)
    return src

def store_document(db: Session, source_id: int, url: str, content_type: str | None, status_code: int | None, checksum: str, raw_bytes: bytes) -> models.SourceDocument:
    doc = db.query(models.SourceDocument).filter(models.SourceDocument.url == url).one_or_none()
    if not doc:
        doc = models.SourceDocument(source_id=source_id, url=url)
    doc.content_type = content_type
    doc.status_code = status_code
    doc.checksum = checksum
    doc.fetched_at = datetime.now(timezone.utc)
    ensure_dir(RAW_DIR)
    # filename based on checksum
    fn = RAW_DIR / f"{checksum}.bin"
    fn.write_bytes(raw_bytes)
    doc.raw_path = str(fn)
    db.add(doc); db.commit(); db.refresh(doc)
    return doc
""")

# Update CLI with Phase-2 commands
cli_path = root/"netchefs/cli.py"
cli = cli_path.read_text(encoding="utf-8")

new_cli = """
import typer, asyncio
from sqlalchemy import text
from sqlalchemy.orm import Session
from .db.init_db import create_all
from .db.base import engine, SessionLocal
from .config import settings
from .ingestion.fetchers.http_fetcher import fetch_url
from .ingestion.crawler import fetch_and_fingerprint, crawl_site
from .ingestion.parsers.html_parser import extract_clean_text
from .ingestion.parsers.pdf_parser import extract_pdf_text
from .ingestion.persist import upsert_source, store_document
from .db import models

app = typer.Typer(help="NetChefs CI - CLI")

@app.command()
def init_db():
    create_all(); typer.echo("tables created")

@app.command()
def ping_db():
    with engine.connect() as conn:
        version = conn.execute(text("select version()")).scalar()
        typer.echo(f"{version}")

@app.command()
def show_config():
    for k, v in settings.__dict__.items():
        typer.echo(f"{k}={v}")

@app.command()
def ingest_url(url: str):
    async def _run():
        try:
            resp = await fetch_url(url, timeout=settings.request_timeout_seconds, headers={"User-Agent": settings.user_agent})
            typer.echo(f"Fetched {url} -> {resp.status_code}, {len(resp.content)} bytes")
        except Exception as e:
            typer.echo(f"Error: {e}")
    asyncio.run(_run())

@app.command()
def add_source(name: str, base_url: str = typer.Option(None), type: models.SourceType = models.SourceType.WEBSITE):
    \"""Create or enable a source.\"""
    with SessionLocal() as db:
        src = upsert_source(db, name=name, type=type, base_url=base_url)
        typer.echo(f"source id={src.id} name={src.name} type={src.type} base_url={src.base_url}")

@app.command()
def list_sources():
    with SessionLocal() as db:
        rows = db.query(models.Source).order_by(models.Source.id).all()
        for r in rows:
            typer.echo(f"{r.id}\\t{r.name}\\t{r.type}\\t{r.base_url}\\t{'enabled' if r.is_enabled else 'disabled'}")

@app.command()
def crawl_url(url: str, source_name: str = typer.Option("adhoc")):
    \"""Fetch a single URL, store raw, and auto-parse text.\"""
    async def _run():
        meta = await fetch_and_fingerprint(url, timeout=settings.request_timeout_seconds, headers={"User-Agent": settings.user_agent})
        with SessionLocal() as db:
            src = upsert_source(db, name=source_name, type=models.SourceType.WEBSITE, base_url=None)
            doc = store_document(db, src.id, meta["final_url"], meta["content_type"], meta["status"], meta["fingerprint"], meta["content"])
            text = ""
            ctype = meta["content_type"] or ""
            if "pdf" in ctype:
                text = extract_pdf_text(meta["content"])
            elif "html" in ctype or ctype == "":
                text = extract_clean_text(meta["content"], url=meta["final_url"]).get("text","")
            # keep a minimal recipe stub if we detect recipe-ish text (prototype heuristic)
            # In Phase 3 we'll move to structured parsing
            if text:
                # Optional: could store text into recipes.notes as raw transcript
                pass
            typer.echo(f"stored doc id={doc.id} url={doc.url} type={ctype} bytes={len(meta['content'])}")
    asyncio.run(_run())

@app.command()
def crawl_site_cmd(seed_url: str, source_name: str, max_pages: int = 20, same_host: bool = True):
    \"""Crawl a site (same host by default), store each page raw.\"""
    async def _run():
        urls = await crawl_site(seed_url, same_host=same_host, max_pages=max_pages)
        typer.echo(f"discovered {len(urls)} urls (cap {max_pages})")
        with SessionLocal() as db:
            src = upsert_source(db, name=source_name, type=models.SourceType.WEBSITE, base_url=seed_url)
        for u in urls:
            try:
                meta = asyncio.run(fetch_and_fingerprint(u, timeout=settings.request_timeout_seconds, headers={"User-Agent": settings.user_agent}))
            except Exception:
                continue
            with SessionLocal() as db:
                doc = store_document(db, src.id, meta["final_url"], meta["content_type"], meta["status"], meta["fingerprint"], meta["content"])
                typer.echo(f"stored doc id={doc.id} url={doc.url} status={meta['status']}")
    asyncio.run(_run())
"""

# Overwrite cli.py completely with merged Phase-2 CLI
w(cli_path, new_cli)
PY

echo "Phase 2 files written."
