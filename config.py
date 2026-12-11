"""
Configuration for the AI Resume Agent.
Everything runs locally via Ollama - no external API keys.
"""

# Ollama local LLM config
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL    = "qwen4:latest"

# Your profile URLs (fill these in)
GITHUB_USERNAME    = "hprem991"           # e.g. "johndoe"
LINKEDIN_PROFILE   = "https://www.linkedin.com/in/hprem991/"
LINKEDIN_TEXT_FILE = "data/linkedin_text.txt"   # Paste your LinkedIn text here if scraping is blocked
GOOGLE_SCHOLAR_ID  = "AJUx8OUAAAAJ"           # extracted from scholar URL

# Paths
RESUME_PATH            = "/Users/prem/Downloads/resume.pdf"
APPLICATION_LOG_PATH   = "data/applications_log.json"
PROFILE_CACHE_PATH     = "data/profile_cache.json"
TAILOR_OUTPUT_DIR      = "data/tailored"

# Job search settings
MAX_APPLICATIONS_PER_RUN = 10
MIN_MATCH_SCORE          = 65

# Tailoring
TAILORING_TEMPERATURE = 0.3
