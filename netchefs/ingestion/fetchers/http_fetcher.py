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
