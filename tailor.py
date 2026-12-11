"""
Tailor — Rewrites your resume for a specific job using
the local LLM. Generates tailored sections and cover letters.
"""

import json
from pathlib import Path
from datetime import datetime
from local_llm import LocalLLM
from config import TAILOR_OUTPUT_DIR


class Tailor:
    """Generates job-specific resume versions and cover letters."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.llm = LocalLLM()

    def tailor_for_job(self, job: dict) -> dict:
        """Full tailoring pipeline for one job."""
        # Analyze job first
        job_analysis = self.llm.analyze_job(job)

        # Tailor the resume
        tailored = self.llm.tailor_resume(
            self.profile, job_analysis
        )

        # Generate cover letter
        cover_letter = self.llm.generate_cover_letter(
            self.profile, job_analysis
        )

        # Suggest gap fixes
        missing = job_analysis.get("must_have_skills", [])
        gap_analysis = {}
        if missing:
            gap_analysis = self.llm.suggest_resume_gaps_fix(
                self.profile, missing
            )

        return {
            "timestamp": datetime.now().isoformat(),
            "job": job,
            "job_analysis": job_analysis,
            "tailored_resume": tailored,
            "cover_letter": cover_letter,
            "gap_analysis": gap_analysis,
        }

    def save_result(self, result: dict) -> str:
        """Save tailored result to disk."""
        out_dir = Path(TAILOR_OUTPUT_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)

        company = result["job"].get("company", "unknown")
        title = result["job"].get("title", "unknown")
        safe_name = f"{company}_{title}"
        safe_name = "".join(
            c for c in safe_name if c.isalnum() or c in "_-"
        ).lower().strip("_-")
        if not safe_name:
            safe_name = "tailored"

        filename = f"{safe_name}.json"
        filepath = out_dir / filename

        with open(filepath, "w") as f:
            json.dump(result, f, indent=2)

        # Also write a human-readable text version
        txt_name = safe_name.replace("_", " ")
        txt_path = out_dir / f"{txt_name}.txt"
        self._write_text_version(result, txt_path)

        return str(filepath)

    def _write_text_version(self, result: dict, path: Path):
        """Write a clean text version of the tailored resume."""
        lines = []
        lines.append("=" * 60)
        lines.append(f"TAILORED RESUME")
        lines.append(
            f"For: {result['job'].get('title', '')} "
            f"@ {result['job'].get('company', '')}"
        )
        lines.append(
            f"Generated: {result['timestamp'][:19]}"
        )
        lines.append("=" * 60)

        tailored = result.get("tailored_resume", {})
        if isinstance(tailored, dict):
            for section, content in tailored.items():
                if section == "keywords_added":
                    continue
                lines.append(f"\n{'─' * 40}")
                lines.append(
                    f"  {section.upper()}"
                )
                lines.append(f"{'─' * 40}")
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict):
                            lines.append(
                                f"  • {json.dumps(item)}"
                            )
                        else:
                            lines.append(f"  • {item}")
                elif isinstance(content, str):
                    for line in content.split("\n"):
                        lines.append(f"  {line}")
                else:
                    lines.append(f"  {content}")

        # Cover letter
        if result.get("cover_letter"):
            lines.append(f"\n{'=' * 60}")
            lines.append("  COVER LETTER")
            lines.append(f"{'=' * 60}")
            lines.append(result["cover_letter"])

        # Keywords
        keywords = tailored.get("keywords_added", [])
        if keywords:
            lines.append(
                f"\nKeywords woven in: {', '.join(keywords)}"
            )

        path.write_text("\n".join(lines))
