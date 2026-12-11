"""
Profile Scanner — Reads your GitHub, LinkedIn, and Google Scholar.
Scrapes and caches professional data for the agent to use.
"""

import json
import re
import time
import requests
from bs4 import BeautifulSoup
from pathlib import Path
from config import (
    GITHUB_USERNAME, LINKEDIN_PROFILE,
    GOOGLE_SCHOLAR_ID, PROFILE_CACHE_PATH,
)


class ProfileScanner:
    """Scans professional profiles and caches the results."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        })
        self.cache_path = Path(PROFILE_CACHE_PATH)
        self.cache = self._load_cache()

    # ── Cache management ──────────────────────────────────────────
    def _load_cache(self) -> dict:
        if self.cache_path.exists():
            with open(self.cache_path) as f:
                return json.load(f)
        return {}

    def _save_cache(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_path, "w") as f:
            json.dump(self.cache, f, indent=2)

    # ── GitHub Scanner ────────────────────────────────────────────
    def scan_github(self, username: str = None) -> dict:
        """Fetch GitHub profile data via GitHub API (no auth needed)."""
        username = username or GITHUB_USERNAME
        if not username:
            return {"error": "No GitHub username configured"}

        cache_key = f"github_{username}"
        if cache_key in self.cache:
            print(f"  [cache] GitHub/{username}")
            return self.cache[cache_key]

        print(f"  [scan] GitHub/{username} ...")
        data = {"username": username}

        try:
            user_url = f"https://api.github.com/users/{username}"
            user_resp = self.session.get(user_url, timeout=15)
            if user_resp.status_code == 200:
                u = user_resp.json()
                data["bio"] = u.get("bio", "")
                data["location"] = u.get("location", "")
                data["blog"] = u.get("blog", "")
                data["public_repos"] = u.get("public_repos", 0)
                data["followers"] = u.get("followers", 0)
                data["following"] = u.get("following", 0)
                data["avatar_url"] = u.get("avatar_url", "")
                data["created_at"] = u.get("created_at", "")
            else:
                data["error"] = f"GitHub user not found: {user_resp.status_code}"
                return data

            repos_url = (
                f"https://api.github.com/users/{username}/repos"
                f"?sort=updated&per_page=30"
            )
            repos_resp = self.session.get(repos_url, timeout=15)
            if repos_resp.status_code == 200:
                repos = repos_resp.json()
                data["repositories"] = []
                for repo in repos:
                    data["repositories"].append({
                        "name": repo.get("name", ""),
                        "description": repo.get("description", ""),
                        "language": repo.get("language", ""),
                        "stars": repo.get("stargazers_count", 0),
                        "forks": repo.get("forks_count", 0),
                        "url": repo.get("html_url", ""),
                        "topics": repo.get("topics", []),
                        "updated_at": repo.get("updated_at", ""),
                    })

                languages = set()
                for repo in data["repositories"]:
                    if repo["language"]:
                        languages.add(repo["language"])
                data["languages_used"] = sorted(languages)

            top_repos = [
                r for r in data.get("repositories", [])
                if r["stars"] > 0
            ][:5]
            data["top_repos"] = [
                {"name": r["name"], "desc": r["description"],
                 "lang": r["language"], "stars": r["stars"]}
                for r in top_repos
            ]

            events_url = (
                f"https://api.github.com/users/{username}/events"
                f"?per_page=30"
            )
            events_resp = self.session.get(events_url, timeout=15)
            if events_resp.status_code == 200:
                events = events_resp.json()
                event_types = {}
                for evt in events:
                    t = evt.get("type", "unknown")
                    event_types[t] = event_types.get(t, 0) + 1
                data["recent_activity"] = event_types

        except requests.RequestException as e:
            data["error"] = str(e)

        self.cache[cache_key] = data
        self._save_cache()
        return data

    # ── LinkedIn Scanner ──────────────────────────────────────────
    def scan_linkedin(self, url: str = None) -> dict:
        """Scrape LinkedIn profile. Falls back to text file if blocked."""
        url = url or LINKEDIN_PROFILE
        if not url:
            return {"error": "No LinkedIn URL configured"}

        cache_key = f"linkedin_{url}"
        if cache_key in self.cache:
            print(f"  [cache] LinkedIn")
            return self.cache[cache_key]

        print(f"  [scan] LinkedIn: {url} ...")
        data = {"url": url}

        try:
            resp = self.session.get(url, timeout=15)
            data["status_code"] = resp.status_code

            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                text = soup.get_text(separator="\n", strip=True)
                data["raw_text"] = text[:8000]
                data["note"] = "Scraped successfully."
            elif resp.status_code in (999, 403):
                from config import LINKEDIN_TEXT_FILE
                fallback = Path(LINKEDIN_TEXT_FILE)
                if fallback.exists():
                    data["raw_text"] = fallback.read_text()
                    data["source"] = "manual_file"
                    data["note"] = f"Used text from {LINKEDIN_TEXT_FILE}"
                    print(f"  [fallback] Read {LINKEDIN_TEXT_FILE}")
                else:
                    data["note"] = (
                        f"LinkedIn blocked scraping. "
                        f"Create {LINKEDIN_TEXT_FILE} and paste your "
                        f"LinkedIn profile text there."
                    )
            else:
                data["note"] = f"HTTP {resp.status_code}"

        except requests.RequestException as e:
            data["error"] = str(e)

        self.cache[cache_key] = data
        self._save_cache()
        return data

    # ── Google Scholar Scanner ────────────────────────────────────
    def scan_google_scholar(self, scholar_id: str = None) -> dict:
        """Scrape Google Scholar profile for publications."""
        scholar_id = scholar_id or GOOGLE_SCHOLAR_ID
        if not scholar_id:
            return {"error": "No Google Scholar ID configured"}

        cache_key = f"scholar_{scholar_id}"
        if cache_key in self.cache:
            print(f"  [cache] Google Scholar")
            return self.cache[cache_key]

        print(f"  [scan] Google Scholar: {scholar_id} ...")
        data = {"scholar_id": scholar_id}

        try:
            url = f"https://scholar.google.com/citations?user={scholar_id}"
            resp = self.session.get(url, timeout=15)

            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")

                name_el = soup.select_one("#gsc_prf_in")
                if name_el:
                    data["name"] = name_el.get_text(strip=True)

                affil_el = soup.select_one(".gsc_prf_il")
                if affil_el:
                    data["affiliation"] = affil_el.get_text(strip=True)

                stats = {}
                rows = soup.select("tr")
                for row in rows:
                    cells = row.select("td, th")
                    if len(cells) >= 4:
                        label = cells[0].get_text(strip=True)
                        if label in ("Citations", "h-index", "i10-index"):
                            stats[label] = cells[1].get_text(strip=True)
                data["stats"] = stats

                publications = []
                for pub_row in soup.select(".gsc_a_tr"):
                    title_el = pub_row.select_one(".gsc_a_at")

                    pub = {}
                    if title_el:
                        pub["title"] = title_el.get_text(strip=True)
                    gray_els = pub_row.select(".gs_gray")
                    if gray_els:
                        pub["authors"] = gray_els[0].get_text(strip=True)
                    if len(gray_els) > 1:
                        pub["venue"] = gray_els[1].get_text(strip=True)

                    if pub.get("title"):
                        publications.append(pub)

                data["publications"] = publications[:20]
                data["publication_count"] = len(publications)

            else:
                data["note"] = f"HTTP {resp.status_code}"

        except requests.RequestException as e:
            data["error"] = str(e)

        self.cache[cache_key] = data
        self._save_cache()
        return data

    # ── Scan everything ───────────────────────────────────────────
    def scan_all(self) -> dict:
        """Scan all configured profiles."""
        results = {}

        if GITHUB_USERNAME:
            results["github"] = self.scan_github()

        if LINKEDIN_PROFILE:
            results["linkedin"] = self.scan_linkedin()

        if GOOGLE_SCHOLAR_ID:
            results["scholar"] = self.scan_google_scholar()

        if not any([GITHUB_USERNAME, LINKEDIN_PROFILE, GOOGLE_SCHOLAR_ID]):
            results["note"] = "No profile URLs configured in config.py."

        return results

    def get_cached(self) -> dict:
        """Return all cached profile data."""
        return self.cache
