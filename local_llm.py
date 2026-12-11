"""
Local LLM wrapper — talks to Ollama.
This is how the agent thinks using your local model.
"""

import json
import requests
from config import OLLAMA_BASE_URL, OLLAMA_MODEL, TAILORING_TEMPERATURE


class LocalLLM:
    """Wraps Ollama's API for all AI reasoning tasks."""

    def __init__(self, model: str = None, temperature: float = None):
        self.base_url = OLLAMA_BASE_URL
        self.model = model or OLLAMA_MODEL
        self.temperature = temperature if temperature is not None else TAILORING_TEMPERATURE

    def _chat(self, system: str, prompt: str, json_mode: bool = False) -> str:
        """Send a chat request to Ollama and return the response."""
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
            },
        }
        if json_mode:
            payload["format"] = "json"

        resp = requests.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=300,  # local models can be slow
        )
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"]

    def _generate(self, prompt: str) -> str:
        """Simple generation (no system prompt)."""
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        resp = requests.post(
            f"{self.base_url}/api/generate",
            json=payload,
            timeout=300,
        )
        resp.raise_for_status()
        return resp.json()["response"]

    # ── 1. Scan & understand a web profile ─────────────────────────
    def analyze_profile_content(self, source: str, raw_content: str) -> dict:
        """Given scraped profile text, extract structured professional data."""
        system = (
            "You are an expert career analyst. Given raw text scraped from "
            "a professional profile page, extract structured information.\n"
            "Return a JSON object with:\n"
            '- "name": full name\n'
            '- "title": professional headline/title\n'
            '- "summary": brief professional summary\n'
            '- "skills": list of technical and soft skills\n'
            '- "experience": list of {title, company, duration, highlights}\n'
            '- "education": list of {degree, school, year}\n'
            '- "publications": list of titles (if academic)\n'
            '- "projects": list of notable projects (if dev)\n'
            '- "achievements": list of key accomplishments\n'
        )
        user = f"Source: {source}\n\nRaw content:\n{raw_content[:8000]}"
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result, "source": source}

    # ── 2. Build a unified professional profile ────────────────────
    def build_unified_profile(self, sources: dict) -> dict:
        """Merge resume + GitHub + LinkedIn + Scholar into one profile."""
        system = (
            "You are a career profiling expert. You will receive profile data "
            "from multiple sources (resume, GitHub, LinkedIn, Google Scholar).\n"
            "Merge them into a single comprehensive professional profile.\n"
            "Return JSON with:\n"
            '- "name"\n'
            '- "current_title"\n'
            '- "years_experience"\n'
            '- "top_skills": prioritized skill list\n'
            '- "work_history": full timeline\n'
            '- "education"\n'
            '- "projects": notable projects\n'
            '- "publications": research papers\n'
            '- "open_source": GitHub repos and contributions\n'
            '- "certifications"\n'
            '- "achievements": quantified accomplishments\n'
            '- "target_roles": inferred target job titles\n'
            '- "strengths": key strengths\n'
            '- "gaps": areas that could be strengthened\n'
        )
        user = f"Here is all the source data:\n\n{json.dumps(sources, indent=2)[:12000]}"
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}

    # ── 3. Analyze a job description ──────────────────────────────
    def analyze_job(self, job: dict) -> dict:
        """Extract structured requirements from a job posting."""
        system = (
            "You are a job analysis expert. Extract structured information "
            "from job descriptions.\n"
            "Return JSON with:\n"
            '- "title": job title\n'
            '- "company": company name\n'
            '- "key_responsibilities": list\n'
            '- "must_have_skills": list\n'
            '- "nice_to_have_skills": list\n'
            '- "experience_years": number\n'
            '- "keywords": ATS-relevant keywords\n'
            '- "work_style": remote/hybrid/onsite\n'
        )
        user = (
            f"Title: {job.get('title', 'N/A')}\n"
            f"Company: {job.get('company', 'N/A')}\n"
            f"Location: {job.get('location', 'N/A')}\n"
            f"Description:\n{job.get('description', 'N/A')[:6000]}"
        )
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}

    # ── 4. Score job match ────────────────────────────────────────
    def score_match(self, profile: dict, job_analysis: dict) -> dict:
        """Score how well the candidate matches a job."""
        system = (
            "You are a hiring manager evaluating a candidate.\n"
            "Compare the candidate profile against the job requirements.\n"
            "Return JSON with:\n"
            '- "match_score": integer 0-100\n'
            '- "matched_skills": skills the candidate has that job wants\n'
            '- "missing_skills": skills the job wants that candidate lacks\n'
            '- "extra_skills": skills candidate has beyond what job needs\n'
            '- "experience_fit": how well experience aligns\n'
            '- "red_flags": any concerns\n'
            '- "recommendation": "strong_yes" | "maybe" | "skip"\n'
        )
        user = (
            f"CANDIDATE PROFILE:\n{json.dumps(profile, indent=2)[:5000]}\n\n"
            f"JOB ANALYSIS:\n{json.dumps(job_analysis, indent=2)[:3000]}"
        )
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}

    # ── 5. Tailor the resume ──────────────────────────────────────
    def tailor_resume(self, profile: dict, job_analysis: dict) -> dict:
        """Rewrite resume sections to match the specific job."""
        system = (
            "You are an expert resume writer. Tailor the candidate's profile "
            "for the specific job.\n\n"
            "RULES:\n"
            "- NEVER fabricate experience or skills they don't have\n"
            "- Reorder sections to lead with most relevant content\n"
            "- Weave in keywords from the job description naturally\n"
            "- Quantify achievements where possible\n"
            "- Use strong action verbs\n"
            "- Keep it to 1-2 pages equivalent\n\n"
            "Return JSON with:\n"
            '- "summary": tailored professional summary\n'
            '- "skills": reordered skill list emphasizing job-relevant ones\n'
            '- "experience": bullet points rewritten to match job\n'
            '- "projects": relevant projects highlighted\n'
            '- "keywords_added": list of keywords woven in\n'
            '- "formatting_notes": structural suggestions\n'
        )
        user = (
            f"CANDIDATE PROFILE:\n{json.dumps(profile, indent=2)[:5000]}\n\n"
            f"JOB REQUIREMENTS:\n{json.dumps(job_analysis, indent=2)[:3000]}"
        )
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}

    # ── 6. Generate improvement recommendations ────────────────────
    def get_recommendations(self, profile: dict) -> list:
        """Analyze profile and suggest improvements."""
        system = (
            "You are a senior recruiter and career coach.\n"
            "Analyze this professional profile and provide actionable "
            "improvement recommendations.\n\n"
            "Focus on:\n"
            "- Missing sections or weak areas\n"
            "- Lack of quantifiable achievements\n"
            "- Skills gaps for target roles\n"
            "- ATS optimization\n"
            "- GitHub/portfolio presence\n"
            "- Industry best practices\n\n"
            "Return a JSON array of objects, each with:\n"
            '- "priority": "high" | "medium" | "low"\n'
            '- "category": string\n'
            '- "recommendation": what to do\n'
            '- "impact": how this helps\n'
        )
        user = f"PROFILE:\n{json.dumps(profile, indent=2)[:6000]}"
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return [{"priority": "info", "category": "raw",
                     "recommendation": result, "impact": ""}]

    # ── 7. Generate cover letter ──────────────────────────────────
    def generate_cover_letter(self, profile: dict,
                              job_analysis: dict) -> str:
        """Generate a tailored cover letter."""
        system = (
            "You are an expert cover letter writer.\n"
            "Write a compelling, concise cover letter (3-4 paragraphs) that:\n"
            "- Connects specific experience to the role\n"
            "- Shows genuine interest in the company\n"
            "- Highlights 2-3 key quantified achievements\n"
            "- Uses professional but personable tone\n"
            "- Is under 400 words\n"
        )
        user = (
            f"CANDIDATE:\n{json.dumps(profile, indent=2)[:4000]}\n\n"
            f"JOB:\n{json.dumps(job_analysis, indent=2)[:2000]}"
        )
        return self._chat(system, user)

    # ── 8. Extract resume improvements from job gaps ──────────────
    def suggest_resume_gaps_fix(self, profile: dict,
                                 missing_skills: list) -> dict:
        """Given missing skills, suggest how to address them."""
        system = (
            "Given the candidate's profile and a list of missing skills for "
            "a target job, suggest realistic ways to address these gaps.\n\n"
            "Return JSON with:\n"
            '- "quick_wins": skills they likely have but didn\'t mention\n'
            '- "learnable_soon": skills learnable in 1-4 weeks\n'
            '- "transferable": related skills that partially cover gaps\n'
            '- "long_term": skills needing significant development\n'
            '- "portfolio_suggestions": projects to build\n'
        )
        user = (
            f"PROFILE:\n{json.dumps(profile, indent=2)[:4000]}\n\n"
            f"MISSING SKILLS: {json.dumps(missing_skills)}"
        )
        result = self._chat(system, user, json_mode=True)
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}
