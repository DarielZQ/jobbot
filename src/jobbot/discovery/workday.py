"""Workday career sites: the public JSON endpoint the site itself uses (no login), or the
sitemap the site offers to crawlers (`listing: sitemap`, ADR-037).

List:   POST https://{host}/wday/cxs/{tenant}/{site}/jobs
Detail: GET  https://{host}/wday/cxs/{tenant}/{site}{externalPath}
Sitemap listing: GET https://{host}/{site}/siteMap.xml -> ".../job/<place>/<title>_<requisition>"
                 no detail: job pages ask for the bot check after a few requests (2026-11-30)
See docs/platforms/workday.md.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import unquote, urlsplit

from jobbot.config import WorkdayTarget
from jobbot.core.http import HttpClient
from jobbot.core.models import Job
from jobbot.discovery.base import Source, require
from jobbot.matching.normalize import normalize_text

PAGE_SIZE = 20  # Workday rejects larger pages
MAX_PAGES = 25
_DAYS = re.compile(r"\b(\d+)\b")
# Most tenants cut their sitemap at 100 jobs, and not the newest ones (seen 2026-11-30): only a
# longer or shorter one is the whole list.
SITEMAP_CAP = 100
_LOC = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
# ".../job/<place>/<title>_<requisition>"; a requisition may end in "-1" (a reposting)
_JOB_PATH = re.compile(r"/job/(?P<place>[^/]+)/(?P<title>[^/]+?)_(?P<req>[A-Za-z0-9-]+)$")


def posted_on(text: str, now: datetime) -> datetime | None:
    """The day of a relative age: "Posted Today", "Posted Yesterday", "Posted 3 Days Ago",
    "Posted 30+ Days Ago" (more than 30: read as 31, past a 30-day limit), or the same in
    Spanish ("Publicado hace 3 días")."""
    folded = normalize_text(text)
    if "today" in folded or "hoy" in folded:
        days = 0
    elif "yesterday" in folded or "ayer" in folded:
        days = 1
    elif match := _DAYS.search(folded):
        days = int(match.group(1)) + ("+" in folded)
    else:
        return None
    return now - timedelta(days=days)


def find_country_facet(facets: list[dict[str, Any]], country: str) -> tuple[str, list[str]] | None:
    """Return (facetParameter, ids) whose descriptors mention the country.

    Workday nests facets differently per tenant, so walk the whole tree. When several
    parameters match, prefer a country-level one; otherwise the one with most ids.
    """
    wanted = normalize_text(country)
    found: dict[str, list[str]] = {}

    def walk(nodes: list[dict[str, Any]], parameter: str) -> None:
        for node in nodes:
            current = node.get("facetParameter", parameter)
            if "id" in node and wanted in normalize_text(node.get("descriptor", "")):
                found.setdefault(parameter, []).append(node["id"])
            if isinstance(node.get("values"), list):
                walk(node["values"], current)

    walk(facets, "")
    found.pop("", None)
    if not found:
        return None
    country_params = [p for p in found if "country" in p.lower()]
    parameter = country_params[0] if country_params else max(found, key=lambda p: len(found[p]))
    return parameter, found[parameter]


class WorkdaySource(Source):
    # Every tenant sits behind the same Cloudflare, which since 2026-11-14 answers repeated
    # queries with a bot check: once a day for all of them, and the first check stops the
    # rest (ADR-032). Postings stay open for weeks.
    platform = "workday"
    once_a_day = True

    def __init__(self, client: HttpClient, target: WorkdayTarget) -> None:
        super().__init__(client)
        self.target = target
        self.name = f"workday:{target.tenant}"
        self._api = f"https://{target.host}/wday/cxs/{target.tenant}/{target.site}"
        self._public = f"https://{target.host}/{target.site}"

    def fetch(self) -> Iterable[Job]:
        require(self.target.country, "el país (region.country)")
        if self.target.listing == "sitemap":
            yield from self._from_sitemap()
            return
        first = self._page(applied_facets={}, offset=0, search_text="")
        facet = find_country_facet(first.get("facets", []), self.target.country)
        if facet:
            parameter, ids = facet
            yield from self._paginate({parameter: ids}, search_text="", facet_applied=True)
        else:
            # No location facet: search by country name and rely on location rules.
            yield from self._paginate({}, search_text=self.target.country, facet_applied=False)

    def enrich(self, job: Job) -> Job:
        if self.target.listing == "sitemap":
            # Each job page is one more request to the Cloudflare in front of Workday, which
            # asked for the bot check at the fourth one (2026-11-30): the job stays as listed.
            return job
        external_path = job.url.removeprefix(self._public)
        data = self.client.get_json(f"{self._api}{external_path}")
        description = data.get("jobPostingInfo", {}).get("jobDescription", "")
        return job.model_copy(update={"description": description})

    def _from_sitemap(self) -> Iterator[Job]:
        """The job pages the sitemap lists in the country. The place in the URL is the posting's
        first location only: a job also open in the country but listed elsewhere is missed."""
        sitemap = f"{self._public}/siteMap.xml"
        xml = self.client.get_text(sitemap, accept="application/xml, text/xml")
        urls = [(node.text or "").strip() for node in ET.fromstring(xml).iter(_LOC)]
        country = normalize_text(self.target.country)
        for url in urls:
            match = _JOB_PATH.search(urlsplit(url).path)
            if match and country in normalize_text(_words(match.group("place"))):
                yield self._from_url(url, match)
        self.listing_complete = len(urls) != SITEMAP_CAP

    def _from_url(self, url: str, match: re.Match[str]) -> Job:
        # The URL drops accented letters ("Lder-de-Produccin"); the real title is on the job
        # page, which is not requested (see `enrich`).
        return Job(
            source=self.name,
            ats="workday",
            ats_job_id=f"{self.target.tenant}:{match.group('req')}",
            company=self.target.company,
            title=_words(match.group("title")),
            location=_words(match.group("place")),
            url=url,
            remote=False,
        )

    def _paginate(
        self, applied_facets: dict[str, list[str]], *, search_text: str, facet_applied: bool
    ) -> Iterator[Job]:
        total: int | None = None
        for page in range(MAX_PAGES):
            offset = page * PAGE_SIZE
            data = self._page(applied_facets, offset=offset, search_text=search_text)
            if total is None:
                total = int(data.get("total") or 0)
            postings = data.get("jobPostings") or []
            for posting in postings:
                # Now and then a posting comes without a link (seen 2026-10-28): nothing to open.
                if posting.get("externalPath"):
                    yield self._to_job(posting, facet_applied)
            if not postings or offset + PAGE_SIZE >= total:
                # A search by country name can rank postings in and out: only the facet is a list
                self.listing_complete = facet_applied
                return

    def _page(
        self, applied_facets: dict[str, list[str]], *, offset: int, search_text: str
    ) -> dict[str, Any]:
        payload = {
            "appliedFacets": applied_facets,
            "limit": PAGE_SIZE,
            "offset": offset,
            "searchText": search_text,
        }
        return self.client.post_json(f"{self._api}/jobs", payload)

    def _to_job(self, posting: dict[str, Any], facet_applied: bool) -> Job:
        external_path = posting["externalPath"]
        bullets = posting.get("bulletFields") or []
        requisition = bullets[0] if bullets else external_path.rsplit("_", 1)[-1]
        location = posting.get("locationsText", "")
        if facet_applied and normalize_text(self.target.country) not in normalize_text(location):
            # e.g. "2 Locations": the facet already guarantees the country.
            location = f"{location} | {self.target.country}".strip(" |")
        posted = posted_on(posting.get("postedOn", ""), datetime.now(UTC))
        return Job(
            source=self.name,
            ats="workday",
            ats_job_id=f"{self.target.tenant}:{requisition}",
            company=self.target.company,
            title=posting.get("title", ""),
            location=location,
            url=f"{self._public}{external_path}",
            remote="remote" in normalize_text(posting.get("remoteType", "")),
            posted_at=posted,
            posted_approx=posted is not None,
        )


def _words(slug: str) -> str:
    """A URL part as words: "Heredia-Costa-Rica" is "Heredia Costa Rica"."""
    return " ".join(unquote(slug).replace("-", " ").split())
