import typer, asyncio
from sqlalchemy import text
from sqlalchemy.orm import Session
from .db.init_db import create_all
from .db.base import engine, SessionLocal
from .config import settings
from .ingestion.fetchers.http_fetcher import fetch_url
from .ingestion.crawler import fetch_and_fingerprint, crawl_site
from .ingestion.sitemap import parse_sitemap_urls
from .ingestion.html_to_recipe import parse_html_document_bytes
from .ingestion.parsers.html_parser import extract_clean_text
from .ingestion.parsers.pdf_parser import extract_pdf_text
from .ingestion.html_to_recipe import parse_html_document_bytes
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
    """Create or enable a source."""
    with SessionLocal() as db:
        src = upsert_source(db, name=name, type=type, base_url=base_url)
        typer.echo(f"source id={src.id} name={src.name} type={src.type} base_url={src.base_url}")

@app.command()
def list_sources():
    with SessionLocal() as db:
        rows = db.query(models.Source).order_by(models.Source.id).all()
        for r in rows:
            typer.echo(f"{r.id}\t{r.name}\t{r.type}\t{r.base_url}\t{'enabled' if r.is_enabled else 'disabled'}")

@app.command()
def crawl_url(url: str, source_name: str = typer.Option("adhoc")):
    """Fetch a single URL, store raw, and auto-parse text."""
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
    """Crawl a site (same host by default), store each page raw."""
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

from pathlib import Path

@app.command()
def parse_html_document(document_id: int):
    with SessionLocal() as db:
        doc = db.query(models.SourceDocument).get(document_id)
        if not doc or not doc.raw_path or not (doc.content_type or "").startswith("text/html"):
            raise typer.Exit(code=1)
        b = Path(doc.raw_path).read_bytes()
        n = parse_html_document_bytes(db, src_doc_id=doc.id, html_bytes=b)
        typer.echo(f"created {n} recipes from document id={doc.id}")

@app.command()
def parse_recent_html(limit: int = 10):
    with SessionLocal() as db:
        rows = db.query(models.SourceDocument)                 .filter(models.SourceDocument.content_type.ilike("%html%"))                 .order_by(models.SourceDocument.id.desc()).limit(limit).all()
        total=0
        for d in rows:
            if not d.raw_path: continue
            b = Path(d.raw_path).read_bytes()
            total += parse_html_document_bytes(db, src_doc_id=d.id, html_bytes=b)
        typer.echo(f"created {total} recipes from last {len(rows)} html docs")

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

from .services.mealplan import MealPlanRequest, build_mealplan

@app.command()
def gen_mealplan(days: int = 5, meals_per_day: int = 3, include_tag: str = typer.Option(None), exclude_tag: str = typer.Option(None), cuisine: str = typer.Option(None), technique: str = typer.Option(None), max_cost_cents: int = typer.Option(None)):
    with SessionLocal() as db:
        req = MealPlanRequest(days=days, meals_per_day=meals_per_day, include_tag=include_tag, exclude_tag=exclude_tag, cuisine=cuisine, technique=technique, max_cost_cents=max_cost_cents)
        plan = build_mealplan(db, req)
        import json
        typer.echo(json.dumps(plan, indent=2))

from .services.costing import compute_recipe_cost_cents

@app.command()
def set_ingredient_cost(name: str, base_unit: str, unit_cost_cents: int):
    with SessionLocal() as db:
        nm = name.strip().lower()
        ing = db.query(models.Ingredient).filter(models.Ingredient.name==nm).one_or_none()
        if not ing:
            ing = models.Ingredient(name=nm)
        ing.base_unit = base_unit.strip().lower()
        ing.unit_cost_cents = int(unit_cost_cents)
        db.add(ing); db.commit(); db.refresh(ing)
        typer.echo(f"ingredient {ing.name} base_unit={ing.base_unit} unit_cost_cents={ing.unit_cost_cents}")

@app.command()
def recalc_cost(recipe_id: int, servings: float = typer.Option(None)):
    with SessionLocal() as db:
        cps = compute_recipe_cost_cents(db, recipe_id, override_servings=servings)
        typer.echo(f"recipe_id={recipe_id} cost_per_serving_cents={cps}")

@app.command()
def recalc_cost_all():
    with SessionLocal() as db:
        n=0
        for r in db.query(models.Recipe).all():
            cps = compute_recipe_cost_cents(db, r.id)
            if cps is not None: n+=1
        typer.echo(f"updated {n} recipes")
