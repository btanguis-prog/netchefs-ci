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
