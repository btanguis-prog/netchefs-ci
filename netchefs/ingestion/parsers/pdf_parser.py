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
        return "\n".join(out)
    except Exception:
        return ""
