"""
Resume Parser — Extracts structured data from PDF or text resumes.
"""

import re
from pathlib import Path


def load_resume(path: str) -> dict:
    """Auto-detect format and load resume."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Resume not found: {path}")

    if p.suffix.lower() == ".pdf":
        return _parse_pdf(p)
    elif p.suffix.lower() in (".txt", ".md"):
        text = p.read_text()
        return _parse_text(text)
    else:
        # Try as text
        text = p.read_text(errors="ignore")
        return _parse_text(text)


def _parse_pdf(path: Path) -> dict:
    """Extract text from PDF resume."""
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("Install pdfplumber: pip install pdfplumber")

    full_text = ""
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n"

    sections = _identify_sections(full_text)
    contact = _extract_contact(full_text)

    return {
        "source": str(path),
        "type": "pdf",
        "raw_text": full_text,
        "sections": sections,
        "contact": contact,
    }


def _parse_text(text: str) -> dict:
    """Parse a plain-text resume."""
    sections = _identify_sections(text)
    contact = _extract_contact(text)
    return {
        "source": "text",
        "type": "text",
        "raw_text": text,
        "sections": sections,
        "contact": contact,
    }


def _identify_sections(text: str) -> dict:
    """Identify common resume sections by headers."""
    section_keywords = {
        "summary": [
            "summary", "objective", "profile", "about",
            "professional summary", "career objective",
        ],
        "experience": [
            "experience", "work experience", "work history",
            "employment", "professional experience",
            "career history",
        ],
        "education": [
            "education", "academic", "qualifications",
            "academic background",
        ],
        "skills": [
            "skills", "technical skills", "competencies",
            "technologies", "tech stack", "core skills",
        ],
        "projects": [
            "projects", "personal projects", "side projects",
            "portfolio",
        ],
        "publications": [
            "publications", "research", "papers", "research papers",
        ],
        "certifications": [
            "certifications", "licenses", "awards", "honors",
            "achievements",
        ],
    }

    lines = text.split("\n")
    sections = {}
    current_section = "header"
    current_lines = []

    for line in lines:
        stripped = line.strip().lower()
        found = False
        for section_name, keywords in section_keywords.items():
            if len(stripped) < 60:
                for kw in keywords:
                    if kw in stripped and len(stripped) < 60:
                        if current_lines:
                            sections[current_section] = "\n".join(
                                current_lines
                            ).strip()
                        current_section = section_name
                        current_lines = []
                        found = True
                        break
            if found:
                break
        if not found:
            current_lines.append(line)

    if current_lines:
        sections[current_section] = "\n".join(current_lines).strip()

    return sections


def _extract_contact(text: str) -> dict:
    """Extract contact information."""
    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone_match = re.search(
        r"(?:\+?1?[\-\s]?)?\(?\d{3}\)?[\-\s.]?\d{3}[\-\s.]?\d{4}",
        text,
    )
    linkedin_match = re.search(
        r"(?:linkedin\.com/in/[\w-]+|(?:https?://)?(?:www\.)?linkedin\.com/[\w/-]+)",
        text,
    )
    github_match = re.search(
        r"(?:github\.com/[\w-]+|(?:https?://)?(?:www\.)?github\.com/[\w-]+)",
        text,
    )
    website_match = re.search(
        r"(?<!@)(?:https?://)?(?:www\.)?[\w-]+\.[\w]{2,}(?:/[\w./-]*)?",
        text,
    )

    return {
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "linkedin": linkedin_match.group(0) if linkedin_match else None,
        "github": github_match.group(0) if github_match else None,
        "website": website_match.group(0) if website_match else None,
    }
