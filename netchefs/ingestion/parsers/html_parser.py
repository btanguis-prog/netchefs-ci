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
