"""
Job Scraper — Searches job boards for relevant listings.
Supports: Indeed, Hacker News Who's Hiring, RemoteOK, WeWorkRemotely.
"""

import json
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class JobListing:
    title: str = ""
    company: str = ""
    location: str = ""
    url: str = ""
    description: str = ""
    source: str = ""
    salary: Optional[str] = None
    tags: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        known = {f.name for f in JobListing.__dataclass_fields__.values()}
        filtered = {k: v for k, v in d.items() if k in known}
        return JobListing(**filtered)


class JobScraper:
    """Scrapes jobs from multiple sources."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36"
            ),
        })

    def search(self, query: str, location: str = "",
               max_results: int = 15) -> list[JobListing]:
        """Search across all configured sources."""
        all_jobs = []
        all_jobs.extend(self._search_remoteok(query))
        all_jobs.extend(self._search_weworkremotely(query))
        all_jobs.extend(self._search_indeed(query, location))

        # Deduplicate by title+company
        seen = set()
        unique = []
        for j in all_jobs:
            key = f"{j.title}|{j.company}"
            if key not in seen:
                seen.add(key)
                unique.append(j)

        return unique[:max_results]

    def fetch_description(self, job: JobListing) -> JobListing:
        """Fetch full description from job URL."""
        if job.description or not job.url:
            return job
        try:
            resp = self.session.get(job.url, timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            # Remove noise
            for tag in soup(["script", "style", "nav", "footer",
                             "header"]):
                tag.decompose()
            # Try main content
            main = (
                soup.select_one("main")
                or soup.select_one("article")
                or soup.select_one(".job-description")
                or soup.select_one("#content")
                or soup.body
            )
            if main:
                job.description = main.get_text(
                    separator="\n", strip=True
                )[:6000]
        except Exception:
            pass
        return job

    # ── RemoteOK ─────────────────────────────────────────────────
    def _search_remoteok(self, query: str) -> list[JobListing]:
        """RemoteOK has a public JSON API."""
        jobs = []
        try:
            url = "https://remoteok.com/api"
            resp = self.session.get(url, timeout=15)
            data = resp.json()
            query_lower = query.lower()
            for item in data[1:]:  # first element is metadata
                title = item.get("position", "")
                tags = item.get("tags", [])
                tag_str = " ".join(str(t) for t in tags).lower()
                company = item.get("company", "")
                if (query_lower in title.lower()
                        or query_lower in tag_str
                        or query_lower in company.lower()):
                    jobs.append(JobListing(
                        title=title,
                        company=company,
                        location=item.get("location", "Remote"),
                        url=item.get("url", ""),
                        description=item.get("description", "")[:3000],
                        source="remoteok",
                        salary=item.get("salary", ""),
                        tags=[str(t) for t in tags],
                    ))
        except Exception:
            pass
        return jobs

    # ── WeWorkRemotely ──────────────────────────────────────────
    def _search_weworkremotely(self, query: str) -> list[JobListing]:
        """WeWorkRemotely RSS/HTML scraping."""
        jobs = []
        try:
            url = "https://weworkremotely.com/remote-jobs/search"
            resp = self.session.get(
                url, params={"term": query}, timeout=15,
            )
            soup = BeautifulSoup(resp.text, "html.parser")
            listings = soup.select(".jobs-container li.job")
            for listing in listings[:10]:
                title_el = listing.select_one(".title")
                company_el = listing.select_one(".company")
                location_el = listing.select_one(".location")
                link_el = listing.select_one("a")

                title = title_el.get_text(strip=True) if title_el else ""
                company = (
                    company_el.get_text(strip=True)
                    if company_el else ""
                )
                company = company.replace(":", "").strip()
                loc = (
                    location_el.get_text(strip=True)
                    if location_el else "Remote"
                )
                href = ""
                if link_el and link_el.get("href"):
                    href = f"https://weworkremotely.com{link_el['href']}"

                if title:
                    jobs.append(JobListing(
                        title=title,
                        company=company,
                        location=loc,
                        url=href,
                        description="",
                        source="weworkremotely",
                    ))
        except Exception:
            pass
        return jobs

    # ── Indeed ───────────────────────────────────────────────────
    def _search_indeed(self, query: str,
                       location: str = "") -> list[JobListing]:
        """Indeed HTML scraping (may be rate-limited)."""
        jobs = []
        try:
            params = {
                "q": query,
                "l": location,
                "sort": "date",
            }
            resp = self.session.get(
                "https://www.indeed.com/jobs",
                params=params,
                timeout=15,
            )
            if resp.status_code in (403, 999):
                return []  # blocked

            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(
                ".job_seen_beacon, .jobsearch-SerpJobCard"
            )
            for card in cards[:10]:
                try:
                    title_el = card.select_one(
                        "h2.jobTitle a, h2 a"
                    )
                    company_el = card.select_one(
                        "[data-testid='company-name'], "
                        ".companyName"
                    )
                    loc_el = card.select_one(
                        "[data-testid='text-location'], "
                        ".companyLocation"
                    )
                    salary_el = card.select_one(
                        "[data-testid='attribute_snippet_testid'], "
                        ".salaryOnly"
                    )
                    link_el = card.select_one("h2 a, a")

                    title = (
                        title_el.get_text(strip=True)
                        if title_el else ""
                    ).replace(":", "").strip()
                    company = (
                        company_el.get_text(strip=True)
                        if company_el else ""
                    )
                    loc = (
                        loc_el.get_text(strip=True)
                        if loc_el else ""
                    )
                    salary = (
                        salary_el.get_text(strip=True)
                        if salary_el else None
                    )

                    href = ""
                    if link_el and link_el.get("href"):
                        href = link_el["href"]
                        if href.startswith("/"):
                            href = (
                                f"https://www.indeed.com{href}"
                            )

                    if title and company:
                        jobs.append(JobListing(
                            title=title,
                            company=company,
                            location=loc,
                            url=href,
                            description="",
                            source="indeed",
                            salary=salary,
                        ))
                except Exception:
                    continue
        except Exception:
            pass
        return jobs

    # ── Manual job from text ────────────────────────────────────
    @staticmethod
    def from_text(title, company, description,
                  location="", url="", source="manual"):
        return JobListing(
            title=title,
            company=company,
            location=location,
            url=url,
            description=description,
            source=source,
        )

    # ── Persistence ──────────────────────────────────────────────
    @staticmethod
    def save_jobs(jobs, path="data/scraped_jobs.json"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(
                [j.to_dict() for j in jobs], f, indent=2
            )

    @staticmethod
    def load_jobs(path="data/scraped_jobs.json"):
        with open(path) as f:
            return [
                JobListing.from_dict(j)
                for j in json.load(f)
            ]


from pathlib import Path
