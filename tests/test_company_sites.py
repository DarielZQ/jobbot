"""Company sites read without Workday's search API (ADR-037) and `always_show` (ADR-038)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from conftest import make_job
from jobbot.config import (
    AlwaysShow,
    EightfoldTarget,
    PhenomTarget,
    Targets,
    WorkdayTarget,
    load_search_rules,
)
from jobbot.core import db
from jobbot.core.models import Job
from jobbot.core.state import Status
from jobbot.daily import job_notes
from jobbot.discovery.base import Source
from jobbot.discovery.eightfold import EightfoldSource
from jobbot.discovery.phenom import PhenomSource
from jobbot.discovery.pipeline import build_sources, expire_old, rescreen, run_source
from jobbot.discovery.workday import WorkdaySource
from jobbot.matching.rules import ALWAYS_SHOWN, RuleSet

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
SITE = "https://acme.wd5.myworkdayjobs.com/Careers"
WORKDAY = WorkdayTarget(
    company="Acme",
    host="acme.wd5.myworkdayjobs.com",
    tenant="acme",
    site="Careers",
    country="Costa Rica",
    listing="sitemap",
)


def _sitemap(paths: Iterable[str]) -> str:
    urls = "".join(f"<url><loc>{SITE}{path}</loc></url>" for path in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset {NS}>{urls}</urlset>'


def _job_page(posting: dict) -> str:
    data = json.dumps({"@context": "http://schema.org", "@type": "JobPosting", **posting})
    return f'<html><head><script type="application/ld+json">{data}</script></head></html>'


# --- Workday through its sitemap -------------------------------------------------------------


def test_workday_sitemap_lists_the_country_jobs_with_workday_ids(make_client) -> None:
    paths = [
        "/job/Cartago-Costa-Rica/Lder-de-Produccin_R-1001",
        "/job/Alajuela-Costa-Rica/Operario-de-Manufactura-II---Turno-A_R-1002-1",
        "/job/Madrid-Spain/Service-Desk-Analyst_R-1003",
        "/introduceYourself",
    ]
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, text=_sitemap(paths))

    source = WorkdaySource(make_client(handler), WORKDAY)
    jobs = list(source.fetch())

    assert asked == [f"{SITE}/siteMap.xml"]  # never the search API
    assert [(j.ats, j.ats_job_id, j.title, j.location) for j in jobs] == [
        ("workday", "acme:R-1001", "Lder de Produccin", "Cartago Costa Rica"),
        ("workday", "acme:R-1002-1", "Operario de Manufactura II Turno A", "Alajuela Costa Rica"),
    ]
    assert jobs[0].url == f"{SITE}/job/Cartago-Costa-Rica/Lder-de-Produccin_R-1001"
    assert source.platform == "workday"
    assert source.listing_complete


def test_workday_sitemap_cut_at_100_jobs_is_not_the_whole_list(make_client) -> None:
    paths = [f"/job/Heredia-Costa-Rica/Analyst_R-{n}" for n in range(100)]
    source = WorkdaySource(
        make_client(lambda _: httpx.Response(200, text=_sitemap(paths))), WORKDAY
    )
    assert len(list(source.fetch())) == 100
    assert not source.listing_complete  # the missing ones may still be open


def test_workday_sitemap_jobs_ask_for_no_job_page(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"no request expected: {request.url}")

    job = make_job(source="workday:acme", ats="workday", ats_job_id="acme:R-1001")
    assert WorkdaySource(make_client(handler), WORKDAY).enrich(job) == job


def test_sitemap_listings_go_before_workday_search(make_client) -> None:
    api = WORKDAY.model_copy(update={"tenant": "beta", "listing": "api"})
    targets = Targets(workday=[api, WORKDAY])
    names = [s.name for s in build_sources(targets, make_client(lambda _: httpx.Response(200)))]
    assert names[:2] == ["workday:acme", "workday:beta"]


# --- Phenom ----------------------------------------------------------------------------------

PHENOM = PhenomTarget(
    company="Acme",
    base_url="https://careers.acme.com/us/en",
    country="Costa Rica",
    workday_tenant="acme",
)
SEARCH_PAGE = (
    '<script>phApp.ddo = {"siteConfig":{"data":{"refNum":"ACME1US","locale":"en_us",'
    '"country":"us"}}}; phApp.pageName = "search-results";</script>'
)


def _phenom_job(job_id: str, title: str, place: str, country: str = "Costa Rica") -> dict:
    return {
        "jobId": job_id,
        "jobSeqNo": f"ACME1US{job_id}EXTERNALENUS",
        "title": title,
        "multi_location": [place],
        "country": country,
        "type": "Full time",
        "postedDate": "2026-11-23T00:00:00.000+0000",
    }


def test_phenom_search_filters_by_country_and_keeps_workday_ids(make_client) -> None:
    pages = {
        0: [_phenom_job("1201", "Network Support Engineer", "Heredia, Heredia, 400803")],
        1: [_phenom_job("1202", "IT Analyst", "Costa Rica - Alajuela")],
    }
    posted: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert str(request.url) == "https://careers.acme.com/us/en/search-results"
            return httpx.Response(200, text=SEARCH_PAGE)
        assert str(request.url) == "https://careers.acme.com/widgets"
        query = json.loads(request.content)
        posted.append(query)
        jobs = pages[query["from"]]
        return httpx.Response(200, json={"refineSearch": {"totalHits": 2, "data": {"jobs": jobs}}})

    source = PhenomSource(make_client(handler), PHENOM)
    first, second = source.fetch()

    assert posted[0]["refNum"] == "ACME1US"
    assert (posted[0]["lang"], posted[0]["country"]) == ("en_us", "us")
    assert posted[0]["selected_fields"] == {"country": ["Costa Rica"]}
    assert [q["from"] for q in posted] == [0, 1]
    assert (first.source, first.ats, first.ats_job_id) == ("phenom:acme", "workday", "acme:1201")
    # The country filter guarantees the country the place leaves out
    assert first.location == "Heredia, Heredia, 400803 | Costa Rica"
    assert second.location == "Costa Rica - Alajuela"
    assert first.url == "https://careers.acme.com/us/en/job/ACME1US1201EXTERNALENUS"
    assert first.posted_at == datetime(2026, 11, 23, tzinfo=UTC)
    assert source.listing_complete


def test_phenom_without_workday_tenant_uses_its_own_ids(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text=SEARCH_PAGE)
        jobs = [_phenom_job("77", "Help Desk", "San José, Costa Rica")]
        return httpx.Response(200, json={"refineSearch": {"totalHits": 1, "data": {"jobs": jobs}}})

    target = PHENOM.model_copy(update={"workday_tenant": ""})
    (job,) = PhenomSource(make_client(handler), target).fetch()
    assert (job.source, job.ats, job.ats_job_id) == ("phenom:acme", "phenom", "careers.acme.com:77")


def test_an_empty_phenom_answer_closes_nothing(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text=SEARCH_PAGE)
        return httpx.Response(200, json={"refineSearch": {"totalHits": 0, "data": {"jobs": []}}})

    source = PhenomSource(make_client(handler), PHENOM)
    assert list(source.fetch()) == []
    assert not source.listing_complete  # maybe the site names the country otherwise


def test_phenom_page_without_settings_is_an_error(make_client) -> None:
    source = PhenomSource(make_client(lambda _: httpx.Response(200, text="<html></html>")), PHENOM)
    with pytest.raises(ValueError, match="refNum"):
        list(source.fetch())


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        (
            '<script>phApp.ddo = {"jobDetail":{"data":{"job":{"description":"<p>Soporte</p>"}}}};'
            " phApp.x = 1;</script>",
            "<p>Soporte</p>",
        ),
        (
            _job_page({"title": "IT Analyst", "description": "&lt;p&gt;Soporte&lt;/p&gt;"}),
            "<p>Soporte</p>",
        ),
    ],
)
def test_phenom_job_page_gives_the_description(make_client, page: str, expected: str) -> None:
    job = make_job(url="https://careers.acme.com/us/en/job/ACME1US1201EXTERNALENUS")
    source = PhenomSource(make_client(lambda _: httpx.Response(200, text=page)), PHENOM)
    assert source.enrich(job).description == expected


# --- Eightfold in front of Workday -----------------------------------------------------------


def test_eightfold_with_workday_tenant_keeps_the_requisition(make_client) -> None:
    target = EightfoldTarget(
        company="Acme", host="apply.acme.com", domain="acme.com", country="Costa Rica",
        workday_tenant="acme",
    )  # fmt: skip
    position = {
        "id": 45257691,
        "displayJobId": "3170439",
        "name": "Fraud Prevention Analyst",
        "locations": ["Heredia, Heredia, Costa Rica"],
        "positionUrl": "/careers/job/45257691",
    }
    asked: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url)
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"data": {"positions": [position], "count": 1}})
        return httpx.Response(200, json={"data": {"jobDescription": "<p>Fraude</p>"}})

    source = EightfoldSource(make_client(handler), target)
    (job,) = source.fetch()
    assert (job.ats, job.ats_job_id) == ("workday", "acme:3170439")
    assert source.enrich(job).description == "<p>Fraude</p>"
    assert asked[-1].params["position_id"] == "45257691"


# --- A complete listing adopts the jobs another source stored first ---------------------------


class FullListing(Source):
    def __init__(self, name: str, jobs: list[Job]) -> None:
        self.name = name
        self.jobs = jobs

    def fetch(self) -> Iterable[Job]:
        yield from self.jobs
        self.listing_complete = True


def test_a_company_moved_to_its_own_site_keeps_its_jobs(conn, rules) -> None:
    def job(job_id: str, title: str, source: str) -> Job:
        return make_job(source=source, ats="workday", ats_job_id=f"acme:{job_id}", title=title)

    run_source(
        FullListing("workday:acme", [job("1", "Service Desk Analyst", "workday:acme"),
                                     job("2", "Help Desk Technician", "workday:acme")]),
        conn, rules,
    )  # fmt: skip
    applied = db.list_jobs(conn)[0].id
    db.mark_applied(conn, applied)
    with conn:  # that was long ago
        conn.execute("UPDATE jobs SET last_seen_at = '2000-01-01T00:00:00+00:00'")
        conn.execute("UPDATE source_listings SET listed_at = '2000-01-01T00:00:00+00:00'")

    # The company's own site lists the first one only: the second closed
    report = run_source(
        FullListing("phenom:acme", [job("1", "Service Desk Analyst", "phenom:acme")]), conn, rules
    )

    assert (report.seen, report.new_matched) == (1, 0)  # no copy of the job already applied to
    rows = {row.title: row for row in db.list_jobs(conn)}
    assert rows["Service Desk Analyst"].source == "phenom:acme"
    assert db.get_job(conn, applied).status is Status.SUBMITTED
    closed = {db.get_job(conn, i).title for i in db.taken_down(conn)}
    assert closed == set()  # the second one is still Workday's: its listing is older
    db.record_listing(conn, "workday:acme", db.utc_now())
    assert {db.get_job(conn, i).title for i in db.taken_down(conn)} == {"Help Desk Technician"}


# --- always_show (ADR-038) -------------------------------------------------------------------


@pytest.fixture
def plant_rules() -> RuleSet:
    search = load_search_rules()
    search.always_show = [AlwaysShow(company="Acme Medical", places=["Cartago"])]
    return RuleSet(search)


def _plant_job(**overrides: object) -> Job:
    return make_job(
        **{"company": "Acme Medical", "title": "Operario de Producción",
           "location": "Cartago Costa Rica", **overrides}
    )  # fmt: skip


def test_always_show_passes_any_role_in_its_places_only(plant_rules) -> None:
    result = plant_rules.evaluate(_plant_job())
    assert (result.ok, result.reason, result.role_family) == (True, ALWAYS_SHOWN, "")
    # Seniority and age do not count either
    old = datetime.now(UTC) - timedelta(days=200)
    assert plant_rules.evaluate(_plant_job(title="Production Manager", posted_at=old)).ok
    # Elsewhere, or another company, the usual filters apply
    assert not plant_rules.evaluate(_plant_job(location="Alajuela Costa Rica")).ok
    assert not plant_rules.evaluate(_plant_job(company="Acme")).ok
    # A job of the candidate's families there keeps its family and needs no note
    it_job = plant_rules.evaluate(_plant_job(title="IT Support Analyst"))
    assert (it_job.ok, it_job.reason) == (True, "")
    assert it_job.role_family


def test_always_shown_jobs_never_expire(conn, plant_rules) -> None:
    old = datetime.now(UTC) - timedelta(days=200)
    run_source(FullListing("workday:acmemed", [_plant_job(posted_at=old)]), conn, plant_rules)
    (row,) = db.list_jobs(conn)
    assert row.status is Status.DISCOVERED
    assert job_notes(row) == ["Fuera de tus áreas: pediste ver todo de esta empresa en este lugar"]

    assert expire_old(conn, plant_rules) == 0
    assert rescreen(conn, plant_rules)["newly_skipped"] == 0
    assert db.get_job(conn, row.id).status is Status.DISCOVERED
