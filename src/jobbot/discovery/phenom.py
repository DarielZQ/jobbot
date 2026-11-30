"""Phenom career sites (HPE, Abbott, P&G...): the search the site's own pages call.

Settings: GET {base_url}/search-results -> refNum, locale and site country in the page
List:     POST https://{host}/widgets, {"ddoKey": "refineSearch"} with the country in
          "selected_fields"
Detail:   GET  {base_url}/job/{jobSeqNo} -> the job in the page's data, or its JobPosting (JSON-LD)
robots.txt of these sites disallows applying and tracking (*/apply, */phenomtrack...), not the
search or the job pages (2026-11-30). Many front a Workday tenant: `workday_tenant` keeps the ids
of the jobs JobBot read from Workday, which blocks programs since 2026-11-14 (ADR-037).
See docs/platforms/phenom.md.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from jobbot.config import PhenomTarget
from jobbot.core.http import HttpClient
from jobbot.core.models import Job
from jobbot.discovery.base import Source, job_posting, require

PAGE_SIZE = 50
MAX_PAGES = 20
_DDO = re.compile(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", re.S)


def page_setting(page: str, key: str, pattern: str = r"[^\"]+") -> str:
    """The first `"key":"value"` of a page whose value matches `pattern`, or ""."""
    match = re.search(rf'"{key}"\s*:\s*"({pattern})"', page)
    return match.group(1) if match else ""


def page_data(page: str) -> dict[str, Any]:
    """The data a Phenom page embeds for its scripts (`phApp.ddo`), or {}."""
    match = _DDO.search(page)
    if not match:
        return {}
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}


class PhenomSource(Source):
    def __init__(self, client: HttpClient, target: PhenomTarget) -> None:
        super().__init__(client)
        self.target = target
        self.base = target.base_url.rstrip("/")
        self.host = urlsplit(self.base).netloc
        self.name = f"phenom:{target.workday_tenant or self.host.split('.')[-2]}"

    def fetch(self) -> Iterable[Job]:
        require(self.target.country, "el país (region.country)")
        page = self.client.get_text(f"{self.base}/search-results", accept="text/html")
        settings = {
            "refNum": page_setting(page, "refNum"),
            "lang": page_setting(page, "locale").lower() or "en_us",
            "country": page_setting(page, "country", "[a-z]{2}") or "us",
        }
        if not settings["refNum"]:
            raise ValueError(f"{self.host} no trae su refNum: puede que ya no sea un sitio Phenom")
        offset = 0
        for _ in range(MAX_PAGES):
            query = self._query(settings, offset)
            search = self.client.post_json(f"https://{self.host}/widgets", query)["refineSearch"]
            jobs = (search.get("data") or {}).get("jobs") or []
            yield from (self._to_job(job) for job in jobs)
            offset += len(jobs)
            if not jobs or offset >= int(search.get("totalHits") or 0):
                # An empty answer may be a country the site names otherwise: it closes nothing.
                self.listing_complete = offset > 0
                return

    def enrich(self, job: Job) -> Job:
        page = self.client.get_text(job.url, accept="text/html")
        detail = ((page_data(page).get("jobDetail") or {}).get("data") or {}).get("job") or {}
        description = detail.get("description") or html.unescape(
            job_posting(page).get("description", "")
        )
        return job.model_copy(update={"description": description})

    def _query(self, settings: dict[str, str], offset: int) -> dict[str, Any]:
        return {
            **settings,
            "deviceType": "desktop",
            "pageName": "search-results",
            "ddoKey": "refineSearch",
            "sortBy": "",
            "subsearch": "",
            "from": offset,
            "jobs": True,
            "counts": True,
            "all_fields": ["country"],
            "size": PAGE_SIZE,
            "clearAll": False,
            "jdsource": "facets",
            "isSliderEnable": False,
            "siteType": "external",
            "keywords": "",
            "global": True,
            "selected_fields": {"country": [self.target.country]},
        }

    def _to_job(self, job: dict[str, Any]) -> Job:
        job_id = str(job.get("jobId") or job.get("reqId") or job["jobSeqNo"])
        tenant = self.target.workday_tenant
        places = job.get("multi_location") or [job.get("cityStateCountry") or job.get("location")]
        location = " / ".join(filter(None, places))
        if self.target.country.lower() not in location.lower():
            location = f"{location} | {job.get('country') or self.target.country}".strip(" |")
        posted = job.get("postedDate") or job.get("dateCreated")
        return Job(
            source=self.name,
            ats="workday" if tenant else "phenom",
            ats_job_id=f"{tenant}:{job_id}" if tenant else f"{self.host}:{job_id}",
            company=self.target.company,
            title=job.get("title", ""),
            location=location,
            url=f"{self.base}/job/{job['jobSeqNo']}",
            remote="remote" in f"{job.get('type', '')} {location}".lower(),
            posted_at=datetime.fromisoformat(posted.replace("+0000", "+00:00")) if posted else None,
        )
