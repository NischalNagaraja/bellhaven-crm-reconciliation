from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .models import WebLocation


CITY_LINE = re.compile(r"^(.+),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$")
KNOWN_OFFERINGS = (
    "Short-Term Rehabilitation & Nursing",
    "Memory Support",
    "Assisted Living",
    "Independent Living",
)


class BellhavenScraper:
    def __init__(self, base_url: str, timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "bellhaven-reconciliation-assessment/1.0"})

    def _get(self, url: str) -> BeautifulSoup:
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return BeautifulSoup(response.text, "html.parser")

    def discover_detail_urls(self) -> list[str]:
        """
        Important: crawl BOTH the homepage and paginated directory.
        The assessment homepage advertises Findlay even though the directory count
        currently omits it.
        """
        discovered: set[str] = set()

        def collect(soup: BeautifulSoup):
            for a in soup.select('a[href]'):
                href = a.get("href", "")
                absolute = urljoin(self.base_url + "/", href)
                parsed = urlparse(absolute)
                if parsed.netloc != urlparse(self.base_url).netloc:
                    continue
                if re.fullmatch(r"/communities/[^/?#]+", parsed.path):
                    discovered.add(f"{parsed.scheme}://{parsed.netloc}{parsed.path}")

        home = self._get(self.base_url + "/")
        collect(home)

        next_url = self.base_url + "/communities"
        visited_pages: set[str] = set()
        while next_url and next_url not in visited_pages:
            visited_pages.add(next_url)
            soup = self._get(next_url)
            collect(soup)

            next_link = None
            for a in soup.select("a[href]"):
                text = a.get_text(" ", strip=True).lower()
                if "next" in text:
                    next_link = urljoin(next_url, a["href"])
                    break
            next_url = next_link

        return sorted(discovered)

    @staticmethod
    def _slice_between(tokens: list[str], start_label: str, end_label: str) -> list[str]:
        try:
            start = tokens.index(start_label) + 1
            end = tokens.index(end_label, start)
        except ValueError as exc:
            raise ValueError(f"Could not parse section {start_label!r} -> {end_label!r}") from exc
        return tokens[start:end]

    def parse_detail(self, url: str) -> WebLocation:
        soup = self._get(url)
        h1 = soup.find("h1")
        if not h1:
            raise ValueError(f"No h1 found on {url}")
        name = h1.get_text(" ", strip=True)

        tokens = [x.strip() for x in soup.get_text("\n", strip=True).splitlines() if x.strip()]

        address_tokens = self._slice_between(tokens, "Address", "Care Offerings")
        care_tokens = self._slice_between(tokens, "Care Offerings", "Administrator")

        city_idx = None
        city = state = zip_code = ""
        for i, token in enumerate(address_tokens):
            m = CITY_LINE.match(token)
            if m:
                city_idx = i
                city, state, zip_code = m.groups()
                break
        if city_idx is None:
            raise ValueError(f"Could not parse city/state/zip on {url}: {address_tokens}")

        street = " ".join(address_tokens[:city_idx]).strip()
        care_blob = " ".join(care_tokens)
        offerings = tuple(x for x in KNOWN_OFFERINGS if x.lower() in care_blob.lower())
        if not offerings and care_blob:
            offerings = (care_blob,)

        return WebLocation(
            source_url=url,
            name=name,
            street=street,
            city=city,
            state=state,
            zip_code=zip_code,
            care_offerings=offerings,
        )

    def scrape_all(self) -> list[WebLocation]:
        urls = self.discover_detail_urls()
        locations = [self.parse_detail(url) for url in urls]

        # Physical location identity: normalized-ish raw street + city/state/zip.
        # Keep first URL for duplicate links.
        unique: dict[tuple[str, str, str, str], WebLocation] = {}
        for loc in locations:
            key = (loc.street.lower(), loc.city.lower(), loc.state, loc.zip_code[:5])
            unique.setdefault(key, loc)
        return list(unique.values())
