"""
Auto Apply — Logs and optionally automates job applications.
Tracks history to avoid duplicates.

NOTE: Full browser automation (Selenium) is included but
requires manual review. LinkedIn blocks most bots.
"""

import json
from pathlib import Path
from datetime import datetime
from config import APPLICATION_LOG_PATH


class ApplicationLogger:
    """Tracks all applications to avoid duplicates."""

    def __init__(self, log_path: str = APPLICATION_LOG_PATH):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.entries = self._load()

    def _load(self) -> list:
        if self.log_path.exists():
            with open(self.log_path) as f:
                return json.load(f)
        return []

    def _save(self):
        with open(self.log_path, "w") as f:
            json.dump(self.entries, f, indent=2)

    def has_applied(self, url: str) -> bool:
        return any(
            e.get("url") == url for e in self.entries
        )

    def log(self, job_title: str, company: str,
            url: str, status: str, score: int = None):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "title": job_title,
            "company": company,
            "url": url,
            "status": status,
            "score": score,
        }
        self.entries.append(entry)
        self._save()

    def stats(self) -> dict:
        total = len(self.entries)
        applied = sum(
            1 for e in self.entries if e["status"] == "applied"
        )
        skipped = sum(
            1 for e in self.entries if e["status"] == "skipped"
        )
        pending = sum(
            1 for e in self.entries if e["status"] == "pending"
        )
        failed = sum(
            1 for e in self.entries if e["status"] == "failed"
        )
        return {
            "total": total,
            "applied": applied,
            "skipped": skipped,
            "pending": pending,
            "failed": failed,
        }

    def get_recent(self, n: int = 10) -> list:
        return self.entries[-n:]


class AutoApply:
    """
    Application engine.

    Modes:
    1. "track" — just logs what was done (default)
    2. "selenium" — attempts browser automation
       WARNING: May violate job board ToS
    """

    def __init__(self, mode: str = "track"):
        self.mode = mode
        self.logger = ApplicationLogger()
        self.driver = None

    def should_apply(self, url: str) -> bool:
        """Check if we haven't already applied."""
        if not url:
            return False
        return not self.logger.has_applied(url)

    def apply(self, job: dict, score: int = 0,
              resume_path: str = "",
              cover_letter: str = "") -> dict:
        """Apply to a job (or log the decision)."""
        url = job.get("url", "")
        title = job.get("title", "")
        company = job.get("company", "")

        if not self.should_apply(url):
            self.logger.log(
                title, company, url, "skipped", score
            )
            return {"status": "skipped",
                    "reason": "already applied"}

        if self.mode == "selenium" and self._can_selenium():
            return self._selenium_apply(
                job, resume_path, cover_letter
            )
        else:
            # Track-only mode: mark as pending
            self.logger.log(
                title, company, url, "pending", score
            )
            return {
                "status": "pending",
                "action": "manual",
                "url": url,
                "note": (
                    f"Apply manually at: {url}"
                ),
            }

    def _can_selenium(self) -> bool:
        try:
            from selenium import webdriver  # noqa
            return True
        except ImportError:
            return False

    def _selenium_apply(self, job, resume_path,
                        cover_letter) -> dict:
        """Attempt Selenium-based application."""
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            import time

            if not self.driver:
                opts = Options()
                opts.add_argument("--no-sandbox")
                opts.add_argument(
                    "--user-agent=Mozilla/5.0 "
                    "(Macintosh; Intel Mac OS X 10_15_7)"
                )
                self.driver = webdriver.Chrome(options=opts)

            url = job.get("url", "")
            self.driver.get(url)
            time.sleep(3)

            # Try to find and click apply
            apply_selectors = [
                "button[aria-label*='Apply']",
                ".jobs-apply-button",
                "a[aria-label*='apply']",
                "button:has-text('Apply')",
            ]

            clicked = False
            for sel in apply_selectors:
                try:
                    btn = self.driver.find_element(
                        By.CSS_SELECTOR, sel
                    )
                    btn.click()
                    clicked = True
                    break
                except Exception:
                    continue

            if clicked:
                # Upload resume if file input exists
                if resume_path:
                    try:
                        file_inputs = (
                            self.driver.find_elements(
                                By.CSS_SELECTOR,
                                "input[type='file']"
                            )
                        )
                        if file_inputs:
                            file_inputs[0].send_keys(
                                resume_path
                            )
                            time.sleep(1)
                    except Exception:
                        pass

                # Fill cover letter
                if cover_letter:
                    try:
                        textareas = (
                            self.driver.find_elements(
                                By.CSS_SELECTOR,
                                "textarea"
                            )
                        )
                        for ta in textareas:
                            label = (
                                ta.get_attribute(
                                    "aria-label"
                                ) or ""
                            ).lower()
                            if (
                                "cover" in label
                                or "letter" in label
                                or "message" in label
                            ):
                                ta.clear()
                                ta.send_keys(cover_letter)
                                break
                    except Exception:
                        pass

                # Log as applied (user should verify)
                self.logger.log(
                    job.get("title", ""),
                    job.get("company", ""),
                    url,
                    "applied",
                    job.get("score"),
                )
                return {"status": "applied", "url": url}
            else:
                self.logger.log(
                    job.get("title", ""),
                    job.get("company", ""),
                    url,
                    "failed",
                )
                return {
                    "status": "failed",
                    "reason": "no apply button found",
                }

        except Exception as e:
            self.logger.log(
                job.get("title", ""),
                job.get("company", ""),
                job.get("url", ""),
                "failed",
            )
            return {"status": "failed", "reason": str(e)}

    def close(self):
        if self.driver:
            self.driver.quit()
            self.driver = None
