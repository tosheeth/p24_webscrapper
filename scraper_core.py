import hashlib
import logging
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.property24.com"
START_PATH = "/for-sale/cape-town/western-cape/432"
LOGGER = logging.getLogger("p24")


@dataclass
class CrawlConfig:
    request_timeout: int = 20
    min_delay_sec: float = 1.0
    max_delay_sec: float = 2.5
    max_retries: int = 3
    backoff_base_sec: float = 1.25
    user_agent: str = "p24-research-crawler/1.0 (+contact: local-dev)"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def text_or_none(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


def digits_to_number(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    cleaned = re.sub(r"[^0-9.]", "", text)
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def listing_id_from_url(url: str) -> str:
    parts = [p for p in urlparse(url).path.split("/") if p]
    return parts[-1] if parts else url


def stable_row_hash(row: Dict[str, Optional[str]]) -> str:
    tracked = [
        str(row.get("url") or ""),
        str(row.get("price") or ""),
        str(row.get("beds") or ""),
        str(row.get("baths") or ""),
        str(row.get("garages") or ""),
        str(row.get("m2") or ""),
        str(row.get("type") or ""),
        str(row.get("listing_date") or ""),
    ]
    payload = "|".join(tracked)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class P24Client:
    def __init__(self, config: Optional[CrawlConfig] = None):
        self.config = config or CrawlConfig()
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.config.user_agent})

    def _sleep(self):
        time.sleep(random.uniform(self.config.min_delay_sec, self.config.max_delay_sec))

    def fetch(self, url: str) -> str:
        last_exc = None
        for attempt in range(1, self.config.max_retries + 1):
            try:
                resp = self.session.get(url, timeout=self.config.request_timeout)
                resp.raise_for_status()
                self._sleep()
                return resp.text
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                wait = self.config.backoff_base_sec ** attempt
                LOGGER.warning("fetch failed attempt %s/%s for %s: %s", attempt, self.config.max_retries, url, exc)
                time.sleep(wait)
        raise RuntimeError(f"Failed to fetch {url}: {last_exc}")

    def get_last_page(self, start_url: str) -> int:
        html = self.fetch(start_url)
        page_soup = BeautifulSoup(html, "html.parser")
        candidates = page_soup.find_all("a", attrs={"rel": "nofollow"})
        pages = [int(a.get_text(strip=True)) for a in candidates if a.get_text(strip=True).isdigit()]
        return max(pages) if pages else 1

    def iter_listing_urls(self, start_url: str, max_pages: Optional[int] = None) -> Iterable[str]:
        last_page = self.get_last_page(start_url)
        if max_pages is not None:
            last_page = min(last_page, max_pages)

        for page_num in range(1, last_page + 1):
            page_url = f"{start_url}/p{page_num}" if page_num > 1 else start_url
            html = self.fetch(page_url)
            page_soup = BeautifulSoup(html, "html.parser")

            cards = page_soup.find_all("div", {"class": "p24_regularTile js_rollover_container"})
            if not cards:
                cards = page_soup.select("a[href*=\"/for-sale/\"]")

            seen = set()
            for card in cards:
                anchor = card.find("a") if getattr(card, "find", None) else card
                if not anchor or not anchor.get("href"):
                    continue
                full = urljoin(BASE_URL, anchor.get("href"))
                if "/for-sale/" not in full or full in seen:
                    continue
                seen.add(full)
                yield full

    def parse_listing(self, url: str) -> Dict[str, Optional[str]]:
        html = self.fetch(url)
        page_soup = BeautifulSoup(html, "html.parser")

        path_parts = [p for p in urlparse(url).path.split("/") if p]
        suburb = None
        if "for-sale" in path_parts:
            idx = path_parts.index("for-sale")
            if idx + 1 < len(path_parts):
                suburb = path_parts[idx + 1]

        def first_text(selector: str) -> Optional[str]:
            node = page_soup.select_one(selector)
            return text_or_none(node.get_text(" ", strip=True) if node else None)

        price_text = first_text("div.p24_price")
        beds_text = first_text("li[title=\"Bedrooms\"]")
        baths_text = first_text("li[title=\"Bathrooms\"]")
        garage_text = first_text("li[title=\"Parking Spaces\"]")
        m2_text = first_text("li[title=\"Floor Size\"]")

        overview_keys = [text_or_none(x.get_text()) for x in page_soup.select("div.col-xs-6.p24_propertyOverviewKey")]
        overview_vals = [text_or_none(x.get_text()) for x in page_soup.select("div.p24_info")]
        kv = {}
        for i, key in enumerate(overview_keys):
            if key and i < len(overview_vals):
                kv[key] = overview_vals[i]

        price = digits_to_number(price_text)
        m2 = digits_to_number(m2_text)
        ppm2 = (price / m2) if (price and m2) else None

        row = {
            "listing_id": listing_id_from_url(url),
            "url": url,
            "suburb": suburb,
            "type": kv.get("Type of Property"),
            "price": int(price) if price else None,
            "beds": int(digits_to_number(beds_text) or 0) or None,
            "baths": int(digits_to_number(baths_text) or 0) or None,
            "garages": int(digits_to_number(garage_text) or 0) or None,
            "m2": float(m2) if m2 else None,
            "ppm2": float(ppm2) if ppm2 else None,
            "listing_date": kv.get("Listing Date"),
            "seen_at": now_iso(),
        }
        row["row_hash"] = stable_row_hash(row)
        return row


def configure_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(message)s")
