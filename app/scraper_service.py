from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urljoin, urlparse
import re

try:
    from scrapling.fetchers import StealthyFetcher
except ModuleNotFoundError as exc:
    StealthyFetcher = None
    _FETCHER_IMPORT_ERROR = exc
else:
    _FETCHER_IMPORT_ERROR = None

if StealthyFetcher is not None:
    StealthyFetcher.adaptive = True


@dataclass(frozen=True)
class SiteConfig:
    key: str
    home_url: str
    card_selectors: tuple[str, ...]
    article_body_selectors: tuple[str, ...]
    article_path_prefixes: tuple[str, ...]


SITE_CONFIGS: dict[str, SiteConfig] = {
    "theblock": SiteConfig(
        key="theblock",
        home_url="https://www.theblock.co/",
        card_selectors=(
            "article",
            "[data-testid='story-card']",
            "[class*='story-card']",
            "[class*='ArticleCard']",
            "main a[href*='/post/']",
        ),
        article_body_selectors=(
            "article",
            "[class*='article-content']",
            "[class*='article-body']",
            "main",
        ),
        article_path_prefixes=("/post/", "/press-releases/"),
    ),
    "cointelegraph": SiteConfig(
        key="cointelegraph",
        home_url="https://cointelegraph.com/",
        card_selectors=(
            "article",
            "li.posts-listing__item",
            "div.post-card-inline",
            "a[href*='/news/']",
        ),
        article_body_selectors=(
            "article",
            "[class*='post-content']",
            "[class*='article__content']",
            "main",
        ),
        article_path_prefixes=("/news/",),
    ),
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple) or isinstance(value, set):
        return list(value)
    return [value]


def _safe_css(node: Any, selector: str, **kwargs: Any) -> list[Any]:
    css_fn = getattr(node, "css", None)
    if not callable(css_fn):
        return []

    try:
        result = css_fn(selector, **kwargs)
        return _as_list(result)
    except TypeError:
        try:
            result = css_fn(selector)
            return _as_list(result)
        except Exception:
            return []
    except Exception:
        return []


def _node_attr(node: Any, attr_name: str) -> str | None:
    get_fn = getattr(node, "get", None)
    if callable(get_fn):
        try:
            value = get_fn(attr_name)
            if isinstance(value, str) and value.strip():
                return value.strip()
        except Exception:
            pass

    for field_name in ("attrs", "attrib", "attributes"):
        attrs = getattr(node, field_name, None)
        if callable(attrs):
            try:
                attrs = attrs()
            except Exception:
                attrs = None
        if isinstance(attrs, dict):
            value = attrs.get(attr_name)
            if isinstance(value, str) and value.strip():
                return value.strip()

    return None


def _node_text(node: Any) -> str | None:
    for field_name in ("text", "text_content", "inner_text", "content", "string"):
        value = getattr(node, field_name, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                value = None
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            if cleaned:
                return cleaned
    return None


def _first_text(node: Any, selectors: tuple[str, ...]) -> str | None:
    for selector in selectors:
        for candidate in _safe_css(node, selector, adaptive=True):
            text = _node_text(candidate)
            if text:
                return text
    return None


def _first_attr(node: Any, selectors: tuple[str, ...], attr_name: str) -> str | None:
    for selector in selectors:
        for candidate in _safe_css(node, selector, adaptive=True):
            value = _node_attr(candidate, attr_name)
            if value:
                return value
    return None


def _first_href(node: Any, base_url: str, selectors: tuple[str, ...]) -> str | None:
    direct_href = _node_attr(node, "href") or _node_attr(node, "data-href") or _node_attr(
        node, "data-url"
    )
    if direct_href:
        return urljoin(base_url, direct_href)

    for selector in selectors:
        for candidate in _safe_css(node, selector, adaptive=True):
            href = _node_attr(candidate, "href")
            if href:
                return urljoin(base_url, href)
    return None


def _normalize_title(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _tokenize_slug(url: str) -> set[str]:
    path = urlparse(url).path.lower().strip("/")
    if not path:
        return set()
    slug = path.split("/")[-1]
    return {token for token in re.findall(r"[a-z0-9]+", slug) if len(token) > 2}


def _is_article_link_for_site(url: str, config: SiteConfig) -> bool:
    parsed = urlparse(url)
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        return False

    target_host = _normalize_host(config.home_url)
    link_host = _normalize_host(url) if parsed.netloc else target_host
    if link_host != target_host and not link_host.endswith(f".{target_host}"):
        return False

    path = parsed.path.lower()
    return any(prefix in path for prefix in config.article_path_prefixes)


def _page_html(page: Any) -> str:
    for attr_name in ("html", "html_content", "content", "body"):
        value = getattr(page, attr_name, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                value = None
        if isinstance(value, str) and value:
            return value
    return ""


def _extract_candidate_article_links(page: Any, config: SiteConfig) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    for anchor in _safe_css(page, "a[href]", adaptive=True, auto_save=True):
        href = _node_attr(anchor, "href")
        if not href:
            continue
        full = urljoin(config.home_url, href)
        if not _is_article_link_for_site(full, config):
            continue
        if full not in seen:
            seen.add(full)
            candidates.append(full)

    html = _page_html(page)
    if html:
        for prefix in config.article_path_prefixes:
            stem = re.escape(prefix.strip("/"))
            patterns = (
                rf"/{stem}/[a-z0-9][a-z0-9\-_/%]*",
                rf"\\/{stem}\\/[a-z0-9][a-z0-9\-_/%]*",
                rf"\\u002F{stem}\\u002F[a-z0-9][a-z0-9\-_/%]*",
            )
            for pattern in patterns:
                for raw_match in re.findall(pattern, html, flags=re.IGNORECASE):
                    rel = (
                        raw_match.replace("\\u002F", "/")
                        .replace("\\/", "/")
                        .replace("%2F", "/")
                    )
                    rel = "/" + rel.lstrip("/")
                    rel = rel.split('"', 1)[0].split("<", 1)[0].split("?", 1)[0]
                    full = urljoin(config.home_url, rel)
                    if not _is_article_link_for_site(full, config):
                        continue
                    if full.endswith("/news/https"):
                        continue
                    if full not in seen:
                        seen.add(full)
                        candidates.append(full)

    return candidates


def _pick_best_link_for_title(
    title: str | None,
    candidate_links: list[str],
    used_links: set[str],
) -> str | None:
    available_links = [link for link in candidate_links if link not in used_links]
    if not available_links:
        return None

    normalized_title = _normalize_title(title)
    title_tokens = {token for token in normalized_title.split() if len(token) > 2}
    if title_tokens:
        best_link: str | None = None
        best_score = 0
        best_ratio = 0.0
        for link in available_links:
            slug_tokens = _tokenize_slug(link)
            if not slug_tokens:
                continue
            score = len(title_tokens & slug_tokens)
            ratio = score / max(len(slug_tokens), 1)
            if score > best_score:
                best_score = score
                best_link = link
                best_ratio = ratio
        if best_link and (best_score >= 3 or (best_score >= 2 and best_ratio >= 0.3)):
            return best_link

    return None


def _build_article_endpoint(url: str | None, site_key: str) -> str | None:
    if not isinstance(url, str) or not url.strip():
        return None
    encoded_url = quote(url, safe="")
    return f"/news/article?site={site_key}&url={encoded_url}"


def _extract_news_from_card(card: Any, config: SiteConfig) -> dict[str, Any] | None:
    title = _first_text(
        card,
        (
            "h1",
            "h2",
            "h3",
            "a",
            "[class*='title']",
            "[class*='headline']",
        ),
    )
    url = _first_href(card, config.home_url, ("a[href]",))
    summary = _first_text(card, ("p", "[class*='summary']", "[class*='excerpt']"))
    published_at = _first_text(card, ("time", "[datetime]", "[class*='date']"))

    if not title and not url:
        return None

    return {
        "site": config.key,
        "title": title,
        "url": url,
        "article_endpoint": _build_article_endpoint(url, config.key),
        "summary": summary,
        "published_at": published_at,
    }


def _normalize_host(url: str) -> str:
    host = urlparse(url).netloc.lower().strip()
    if host.startswith("www."):
        return host[4:]
    return host


def _detect_site_key_from_url(url: str) -> str | None:
    target_host = _normalize_host(url)
    if not target_host:
        return None

    for key, config in SITE_CONFIGS.items():
        config_host = _normalize_host(config.home_url)
        if target_host == config_host or target_host.endswith(f".{config_host}"):
            return key
    return None


def _ensure_fetcher_ready() -> None:
    if StealthyFetcher is None:
        raise RuntimeError(
            "Scrapling fetchers dependencies are missing. "
            "Install with: uv add 'scrapling[fetchers]'."
        ) from _FETCHER_IMPORT_ERROR


def _extract_article_content(page: Any, config: SiteConfig | None) -> tuple[str | None, list[str]]:
    selectors = config.article_body_selectors if config else ("article", "main")

    for selector in selectors:
        for container in _safe_css(page, selector, adaptive=True):
            paragraphs: list[str] = []
            for paragraph_node in _safe_css(container, "p", adaptive=True):
                paragraph = _node_text(paragraph_node)
                if paragraph and len(paragraph) >= 40:
                    paragraphs.append(paragraph)
            if len(paragraphs) >= 3:
                return "\n\n".join(paragraphs[:60]), paragraphs[:60]

    fallback_paragraphs: list[str] = []
    for paragraph_node in _safe_css(page, "p", adaptive=True):
        paragraph = _node_text(paragraph_node)
        if paragraph and len(paragraph) >= 40:
            fallback_paragraphs.append(paragraph)
        if len(fallback_paragraphs) >= 60:
            break

    if fallback_paragraphs:
        return "\n\n".join(fallback_paragraphs), fallback_paragraphs

    return None, []


def scrape_article_details(url: str, site_key: str | None = None) -> dict[str, Any]:
    _ensure_fetcher_ready()

    resolved_site_key = site_key or _detect_site_key_from_url(url)
    config = SITE_CONFIGS.get(resolved_site_key) if resolved_site_key else None

    page = StealthyFetcher.fetch(
        url,
        headless=True,
        network_idle=True,
    )

    title = _first_attr(
        page,
        (
            "meta[property='og:title']",
            "meta[name='twitter:title']",
            "meta[name='title']",
        ),
        "content",
    ) or _first_text(page, ("h1", "[class*='headline']", "[class*='title']"))

    summary = _first_attr(
        page,
        (
            "meta[name='description']",
            "meta[property='og:description']",
            "meta[name='twitter:description']",
        ),
        "content",
    ) or _first_text(page, ("article p", "main p", "p"))

    author = _first_attr(
        page,
        (
            "meta[name='author']",
            "meta[property='article:author']",
            "[rel='author']",
        ),
        "content",
    ) or _first_text(page, ("[class*='author']", "[data-testid*='author']"))

    published_at = _first_attr(
        page,
        (
            "meta[property='article:published_time']",
            "meta[name='pubdate']",
            "meta[name='date']",
            "time[datetime]",
        ),
        "content",
    ) or _first_attr(page, ("time[datetime]",), "datetime") or _first_text(
        page,
        ("time", "[class*='date']", "[data-testid*='date']"),
    )

    content, paragraphs = _extract_article_content(page, config)

    return {
        "site": resolved_site_key,
        "url": url,
        "title": title,
        "summary": summary,
        "author": author,
        "published_at": published_at,
        "content": content,
        "paragraphs": paragraphs,
        "paragraph_count": len(paragraphs),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def scrape_site_news(site_key: str, limit: int = 10, include_article: bool = False) -> dict[str, Any]:
    _ensure_fetcher_ready()

    if site_key not in SITE_CONFIGS:
        raise ValueError(f"Unsupported site '{site_key}'")

    config = SITE_CONFIGS[site_key]
    page = StealthyFetcher.fetch(
        config.home_url,
        headless=True,
        network_idle=True,
    )

    cards: list[Any] = []
    for selector in config.card_selectors:
        cards = _safe_css(page, selector, adaptive=True, auto_save=True)
        if cards:
            break

    candidate_links = _extract_candidate_article_links(page, config)

    items: list[dict[str, Any]] = []
    seen_links: set[str] = set()
    seen_titles: set[str] = set()

    for card in cards:
        parsed = _extract_news_from_card(card, config)
        if not parsed:
            continue

        normalized_title = _normalize_title(parsed.get("title"))
        if normalized_title and normalized_title in seen_titles:
            continue

        url = parsed.get("url")
        if not isinstance(url, str) or not url.strip():
            guessed = _pick_best_link_for_title(parsed.get("title"), candidate_links, seen_links)
            if guessed:
                parsed["url"] = guessed
                url = guessed

        parsed["article_endpoint"] = _build_article_endpoint(url, config.key)

        if isinstance(url, str) and url in seen_links:
            continue
        if isinstance(url, str):
            seen_links.add(url)
        if normalized_title:
            seen_titles.add(normalized_title)

        if include_article and isinstance(url, str):
            try:
                parsed["article"] = scrape_article_details(url, site_key=config.key)
            except Exception as exc:
                parsed["article_error"] = str(exc)

        items.append(parsed)
        if len(items) >= limit:
            break

    return {
        "site": config.key,
        "source_url": config.home_url,
        "count": len(items),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "items": items,
    }
