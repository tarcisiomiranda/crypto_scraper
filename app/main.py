from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query

from app.scraper_service import SITE_CONFIGS, scrape_article_details, scrape_site_news

app = FastAPI(
    title="Crypto News Scraper API",
    description="Scrapes crypto news websites and returns normalized JSON.",
    version="0.1.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/news")
async def get_news(
    site: Literal["all", "theblock", "cointelegraph"] = Query(default="all"),
    limit: int = Query(default=10, ge=1, le=50),
    include_article: bool = Query(
        default=False,
        description="When true, opens each article URL and includes full article data.",
    ),
) -> dict[str, Any]:
    if site == "all":
        tasks = [
            asyncio.to_thread(scrape_site_news, site_key, limit, include_article)
            for site_key in SITE_CONFIGS
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        payload: list[dict[str, Any]] = []
        for site_key, result in zip(SITE_CONFIGS, results):
            if isinstance(result, Exception):
                payload.append(
                    {
                        "site": site_key,
                        "error": str(result),
                        "count": 0,
                        "items": [],
                    }
                )
            else:
                payload.append(result)

        return {
            "requested_site": "all",
            "sites": payload,
            "total_items": sum(site_result.get("count", 0) for site_result in payload),
        }

    try:
        result = await asyncio.to_thread(scrape_site_news, site, limit, include_article)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Scraping failed for {site}: {exc}") from exc

    return {"requested_site": site, "include_article": include_article, "site": result}


@app.get("/news/article")
async def get_news_article(
    url: str = Query(..., description="News URL to open and extract full article data."),
    site: Literal["auto", "theblock", "cointelegraph"] = Query(default="auto"),
) -> dict[str, Any]:
    resolved_site = None if site == "auto" else site
    try:
        article = await asyncio.to_thread(scrape_article_details, url, resolved_site)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to open article: {exc}") from exc

    return {
        "requested_url": url,
        "requested_site": site,
        "article": article,
    }
