"""
Job Matcher — Uses local LLM to score and rank jobs
against the candidate's full profile.
"""

from local_llm import LocalLLM


class JobMatcher:
    """Matches jobs to candidate profile using LLM reasoning."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.llm = LocalLLM()

    def score_job(self, job: dict) -> dict:
        """Score a single job against the profile."""
        # Step 1: Analyze the job
        job_analysis = self.llm.analyze_job(job)

        # Step 2: Score the match
        match = self.llm.score_match(self.profile, job_analysis)

        return {
            "job": job,
            "analysis": job_analysis,
            "match": match,
            "score": match.get("match_score", 0),
            "recommendation": match.get(
                "recommendation", "maybe"
            ),
        }

    def rank_jobs(self, jobs: list[dict],
                  progress_callback=None) -> list[dict]:
        """Score and rank all jobs, best match first."""
        results = []
        total = len(jobs)

        for i, job in enumerate(jobs):
            if progress_callback:
                progress_callback(i + 1, total, job)

            try:
                scored = self.score_job(job)
                results.append(scored)
            except Exception as e:
                results.append({
                    "job": job,
                    "score": 0,
                    "recommendation": "error",
                    "error": str(e),
                })

        # Sort by score descending
        results.sort(
            key=lambda x: x.get("score", 0), reverse=True
        )
        return results
