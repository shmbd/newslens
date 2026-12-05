"""Respectful RSS/Atom and article metadata crawler for Cloudflare Python Workers."""

from __future__ import annotations

import asyncio
import hashlib
import re
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Awaitable, Callable
from bs4 import BeautifulSoup

try:
    from .sources import NewsSource
except ImportError:
    from sources import NewsSource

USER_AGENT = "NewsLensBD/0.2 (+https://github.com/shmbd/newslens)"
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5",
}

Fetcher = Callable[[str, dict[str, str]], Awaitable[tuple[int, str]]]


@dataclass
class CrawledArticle:
    id: str
    source_id: str
    source_name: str
    source_language: str
    category: str
    title: str
    url: str
    published_at: str
    fetched_at: str
    excerpt: str
    body_text: str
    image_url: str | None
    event_key: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    # Strip common tracking parameters while preserving meaningful query args
    query_pairs = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(("utm_", "fbclid", "gclid", "mc_"))
    ]
    clean_query = urllib.parse.urlencode(query_pairs)
    clean_path = parsed.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(
        (parsed.scheme.lower(), parsed.netloc.lower(), clean_path, clean_query, "")
    )


def article_id_for_url(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


def parse_timestamp(raw: str | None, fallback_iso: str) -> str:
    if not raw or not raw.strip():
        return fallback_iso
    text = raw.strip()
    dt: datetime | None = None
    # Try RFC 2822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        dt = None

    # Try ISO 8601 (Atom updated/published)
    if dt is None:
        try:
            normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
            dt = datetime.fromisoformat(normalized)
        except ValueError:
            return fallback_iso

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)

    # Guard against Bangladeshi RSS feeds that emit Dhaka local time (+06:00) labeled as GMT/UTC
    try:
        ref_str = fallback_iso[:-1] + "+00:00" if fallback_iso.endswith("Z") else fallback_iso
        ref_dt = datetime.fromisoformat(ref_str)
        if ref_dt.tzinfo is None:
            ref_dt = ref_dt.replace(tzinfo=timezone.utc)
        ahead_seconds = (dt - ref_dt).total_seconds()
        if ahead_seconds > 600:  # > 10 minutes in the future
            from datetime import timedelta

            if ahead_seconds <= 7 * 3600:
                dt = dt - timedelta(hours=6)
            if (dt - ref_dt).total_seconds() > 600:
                dt = ref_dt
    except ValueError:
        pass

    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def strip_html(raw: str | None, max_chars: int = 600) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return text


async def default_http_fetch(url: str, headers: dict[str, str]) -> tuple[int, str]:
    """Fetch text using Cloudflare Workers runtime fetch, with CPython fallback."""
    try:
        from workers import fetch as cf_fetch  # type: ignore

        try:
            response = await cf_fetch(url, headers=headers)
        except TypeError:
            import js  # type: ignore
            from pyodide.ffi import to_js  # type: ignore

            opts = to_js({"headers": headers}, dict_converter=js.Object.fromEntries)
            response = await cf_fetch(url, opts)
        status = int(response.status)
        body = await response.text()
        return status, body
    except ImportError:
        def _sync_fetch() -> tuple[int, str]:
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    charset = resp.headers.get_content_charset() or "utf-8"
                    return resp.status, resp.read().decode(charset, errors="replace")
            except urllib.error.HTTPError as exc:
                return exc.code, ""

        return await asyncio.to_thread(_sync_fetch)


class RobotsCache:
    """In-run cache for per-origin robots.txt rules."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self._parsers: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    async def is_allowed(self, url: str) -> bool:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            robots_url = f"{origin}/robots.txt"
            parser: urllib.robotparser.RobotFileParser | None = None
            try:
                status, body = await self._fetcher(robots_url, {"User-Agent": USER_AGENT})
                if 200 <= status < 300 and body:
                    rp = urllib.robotparser.RobotFileParser()
                    rp.set_url(robots_url)
                    rp.parse(body.splitlines())
                    parser = rp
            except Exception:
                # If robots.txt cannot be reached transiently, fail open for standard RSS
                parser = None
            self._parsers[origin] = parser

        parser = self._parsers[origin]
        if parser is None:
            return True
        return parser.can_fetch(USER_AGENT, url)


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _extract_image_from_xml_item(item: ET.Element, html_description: str) -> str | None:
    for child in item:
        name = _local_name(child.tag)
        if name in ("content", "thumbnail", "enclosure"):
            url = child.attrib.get("url") or child.attrib.get("href")
            mime = child.attrib.get("type", "")
            if url and (not mime or mime.startswith("image/") or name == "thumbnail"):
                normalized = normalize_url(url)
                if normalized:
                    return normalized
    if html_description:
        soup = BeautifulSoup(html_description, "html.parser")
        img = soup.find("img")
        if img and img.get("src"):
            normalized = normalize_url(str(img.get("src")))
            if normalized:
                return normalized
    return None


def parse_feed_xml(
    xml_text: str,
    source: NewsSource,
    max_items: int,
    fetched_at: str,
) -> list[CrawledArticle]:
    """Parse RSS 2.0 or Atom XML into normalized CrawledArticle records."""
    cleaned_xml = xml_text.lstrip("\ufeff").strip()
    if not cleaned_xml:
        return []
    try:
        root = ET.fromstring(cleaned_xml)
    except ET.ParseError:
        return []

    articles: list[CrawledArticle] = []
    seen_urls: set[str] = set()
    root_name = _local_name(root.tag)

    entries: list[ET.Element] = []
    if root_name == "feed":
        entries = [el for el in root if _local_name(el.tag) == "entry"]
    else:
        channel = next((el for el in root if _local_name(el.tag) == "channel"), root)
        entries = [el for el in channel if _local_name(el.tag) == "item"]
        if not entries:
            entries = [el for el in root if _local_name(el.tag) == "item"]

    for entry in entries:
        if len(articles) >= max_items:
            break

        title = ""
        link = ""
        raw_date = ""
        raw_desc = ""
        raw_content = ""
        item_category = source.category

        for child in entry:
            tag = _local_name(child.tag)
            text = "".join(child.itertext()).strip()
            if tag == "title" and not title:
                title = strip_html(text, max_chars=260)
            elif tag == "link" and not link:
                href = child.attrib.get("href", "").strip()
                rel = child.attrib.get("rel", "alternate").strip().lower()
                if href and rel in ("alternate", ""):
                    link = href
                elif text:
                    link = text
            elif tag in ("pubdate", "published", "updated", "date") and not raw_date:
                raw_date = text
            elif tag in ("description", "summary") and not raw_desc:
                raw_desc = text
            elif tag in ("encoded", "content") and not raw_content:
                raw_content = text
            elif tag == "category" and text and item_category == source.category:
                item_category = strip_html(text, max_chars=40) or source.category

        clean_url = normalize_url(link)
        if not title or not clean_url or clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)

        excerpt = strip_html(raw_desc or raw_content, max_chars=420)
        body_text = strip_html(raw_content or raw_desc, max_chars=2000)
        image_url = _extract_image_from_xml_item(entry, raw_content or raw_desc)
        published_at = parse_timestamp(raw_date, fetched_at)

        articles.append(
            CrawledArticle(
                id=article_id_for_url(clean_url),
                source_id=source.id,
                source_name=source.name,
                source_language=source.language,
                category=item_category,
                title=title,
                url=clean_url,
                published_at=published_at,
                fetched_at=fetched_at,
                excerpt=excerpt,
                body_text=body_text,
                image_url=image_url,
                event_key="",
            )
        )

    return articles


def extract_article_details_from_html(html: str) -> tuple[str, str | None]:
    """Extract clean lead paragraphs and og:image from a public article HTML page."""
    soup = BeautifulSoup(html, "html.parser")

    image_url: str | None = None
    og_img = soup.find("meta", attrs={"property": "og:image"}) or soup.find(
        "meta", attrs={"name": "twitter:image"}
    )
    if og_img and og_img.get("content"):
        candidate = normalize_url(str(og_img.get("content")))
        if candidate:
            image_url = candidate

    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
        tag.decompose()

    container = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs: list[str] = []
    for p in container.find_all("p"):
        text = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        if len(text) >= 45:
            paragraphs.append(text)
        if len(paragraphs) >= 6:
            break

    body = " ".join(paragraphs)
    if len(body) > 2200:
        body = body[:2199].rsplit(" ", 1)[0] + "…"
    return body, image_url


async def crawl_source(
    source: NewsSource,
    max_articles: int = 8,
    fetcher: Fetcher = default_http_fetch,
    robots: RobotsCache | None = None,
    enrich_pages: bool = False,
) -> tuple[list[CrawledArticle], str | None]:
    """Fetch a source feed and optionally enrich missing excerpts/images respecting robots.txt."""
    robots_cache = robots or RobotsCache(fetcher)
    fetched_at = utc_now_iso()

    if not await robots_cache.is_allowed(source.feed_url):
        return [], f"{source.id}: blocked by robots.txt"

    try:
        status, feed_body = await fetcher(source.feed_url, REQUEST_HEADERS)
    except Exception as exc:
        return [], f"{source.id}: fetch failed ({exc})"

    if status < 200 or status >= 300:
        return [], f"{source.id}: HTTP {status}"

    articles = parse_feed_xml(feed_body, source, max_items=max_articles, fetched_at=fetched_at)
    if not articles or not enrich_pages:
        return articles, None

    # Enrich only articles missing substantial body text or image, strictly respecting robots.txt
    for article in articles:
        if len(article.body_text) >= 240 and article.image_url:
            continue
        if not await robots_cache.is_allowed(article.url):
            continue
        try:
            page_status, html = await fetcher(article.url, REQUEST_HEADERS)
            if 200 <= page_status < 300 and html:
                body, og_image = extract_article_details_from_html(html)
                if len(body) > len(article.body_text):
                    article.body_text = body
                    if not article.excerpt:
                        article.excerpt = body[:360].rsplit(" ", 1)[0] + "…" if len(body) > 360 else body
                if not article.image_url and og_image:
                    article.image_url = og_image
        except Exception:
            continue

    return articles, None


def is_safe_public_url(url: str) -> bool:
    """Validate that a user-supplied URL uses http(s) and does not point to localhost or private IPs."""
    parsed = urllib.parse.urlsplit((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower().strip(".")
    if host in ("localhost", "0.0.0.0", "::1") or host.endswith((".local", ".internal", ".localhost")):
        return False
    if re.match(r"^(127\.|10\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)", host):
        return False
    return "." in host


async def discover_feed_url(
    homepage_url: str,
    fetcher: Fetcher = default_http_fetch,
    robots: RobotsCache | None = None,
) -> str | None:
    """Auto-discover a working public RSS/Atom feed URL from a newspaper's homepage."""
    if not is_safe_public_url(homepage_url):
        return None
    robots_cache = robots or RobotsCache(fetcher)
    base = homepage_url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(base)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    candidates: list[str] = []

    if await robots_cache.is_allowed(base):
        try:
            status, html = await fetcher(base, REQUEST_HEADERS)
            if 200 <= status < 300 and html:
                soup = BeautifulSoup(html[:80000], "html.parser")
                for link in soup.find_all("link", href=True):
                    link_type = str(link.get("type") or "").lower()
                    if "rss" in link_type or "atom" in link_type:
                        resolved = urllib.parse.urljoin(base + "/", str(link["href"]).strip())
                        if is_safe_public_url(resolved) and resolved not in candidates:
                            candidates.append(resolved)
        except Exception:
            pass

    for suffix in ("/feed", "/feed/", "/rss.xml", "/rss/rss.xml", "/feed/rss.xml"):
        candidate = origin + suffix
        if candidate not in candidates:
            candidates.append(candidate)

    probe_source = NewsSource(
        id="probe",
        name="Probe",
        native_name="",
        language="bn",
        category="National",
        homepage_url=origin,
        feed_url=origin,
    )
    now_iso = utc_now_iso()

    for url in candidates[:6]:
        if not await robots_cache.is_allowed(url):
            continue
        try:
            status, body = await fetcher(url, REQUEST_HEADERS)
            if 200 <= status < 300 and parse_feed_xml(body, probe_source, max_items=1, fetched_at=now_iso):
                return url
        except Exception:
            continue

    return None

