"""
AI Resume Agent — Main orchestrator.

Uses your LOCAL LLM (Ollama) to:
1. Scan your GitHub, LinkedIn, Google Scholar
2. Read and parse your resume
3. Search job boards
4. Score jobs against your profile
5. Tailor your resume per job
6. Generate cover letters
7. Track or auto-apply

Usage:
    python agent.py scan          - Scan all your profiles
    python agent.py recommend     - Get resume improvement tips
    python agent.py search        - Search and rank jobs
    python agent.py tailor        - Tailor resume for a job
    python agent.py full          - Full pipeline: scan + search + tailor
    python agent.py apply         - Auto-apply to high-match jobs
"""

import sys
import json
import argparse
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()

# Lazy imports to show nice errors
def check_deps():
    try:
        import requests
        import bs4
        import rich
    except ImportError as e:
        console.print(f"[red]Missing dependency: {e}[/red]")
        console.print("Run: pip install -r requirements.txt")
        sys.exit(1)


def load_profile_and_resume():
    """Load resume + all profiles, merge into unified profile."""
    from resume_parser import load_resume
    from profile import ProfileScanner
    from local_llm import LocalLLM
    from config import RESUME_PATH

    console.print("\n[bold]Loading your professional profile...[/bold]\n")

    # 1. Load resume
    resume_data = load_resume(RESUME_PATH)
    console.print(f"  [green]+[/green] Resume parsed: {len(resume_data['sections'])} sections")

    # 2. Scan profiles
    scanner = ProfileScanner()
    profiles = scanner.scan_all()

    for source, data in profiles.items():
        if isinstance(data, dict) and "error" not in data:
            console.print(f"  [green]+[/green] {source} scanned")
        elif isinstance(data, dict):
            console.print(f"  [yellow]![/yellow] {source}: {data.get('error', 'partial data')}")

    # 3. Build unified profile via LLM
    sources = {
        "resume": resume_data,
        "profiles": profiles,
    }

    console.print("\n[bold]Building unified profile with LLM...[/bold]")
    llm = LocalLLM()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Thinking locally...", total=None)
        unified = llm.build_unified_profile(sources)

    console.print("  [green]+[/green] Unified profile built\n")

    # Cache it
    cache_path = Path("data/profile_cache.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    existing = scanner.get_cached()
    existing["unified_profile"] = unified
    scanner._save_cache()

    return unified, resume_data


def cmd_scan(args):
    """Scan all profiles and show results."""
    check_deps()
    console.print(Panel.fit(
        "[bold cyan]AI Resume Agent - Profile Scanner[/bold cyan]",
        border_style="cyan",
    ))
    unified, resume_data = load_profile_and_resume()

    # Show profile summary
    if isinstance(unified, dict):
        name = unified.get("name", "Unknown")
        title = unified.get("current_title", "")
        years = unified.get("years_experience", "?")
        skills = unified.get("top_skills", [])
        gaps = unified.get("gaps", [])

        console.print(Panel(
            f"[bold]{name}[/bold]\n"
            f"Title: {title}\n"
            f"Experience: {years} years\n"
            f"Top Skills: {', '.join(skills[:10] if isinstance(skills, list) else [])}\n"
            f"Gaps: {', '.join(gaps[:5] if isinstance(gaps, list) else [])}",
            title="Your Profile",
            border_style="green",
        ))


def cmd_recommend(args):
    """Get resume improvement recommendations."""
    check_deps()
    console.print(Panel.fit(
        "[bold cyan]AI Resume Agent - Recommendations[/bold cyan]",
        border_style="cyan",
    ))
    unified, _ = load_profile_and_resume()

    from local_llm import LocalLLM
    console.print("[bold]Analyzing for improvements...[/bold]\n")

    llm = LocalLLM()
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Local LLM thinking...", total=None)
        recs = llm.get_recommendations(unified)

    if isinstance(recs, list):
        table = Table(title="Resume Improvements")
        table.add_column("Priority", style="bold")
        table.add_column("Category")
        table.add_column("Recommendation")
        table.add_column("Impact")

        styles = {"high": "[red]HIGH[/red]", "medium": "[yellow]MED[/yellow]", "low": "[green]LOW[/green]"}
        for rec in recs:
            if isinstance(rec, dict):
                p = styles.get(rec.get("priority", ""), rec.get("priority", "?"))
                table.add_row(p, rec.get("category", ""), rec.get("recommendation", ""), rec.get("impact", ""))

        console.print(table)
    else:
        console.print(str(recs))


def cmd_search(args):
    """Search jobs and rank them."""
    check_deps()
    from config import MAX_APPLICATIONS_PER_RUN
    from job_scraper import JobScraper
    from job_matcher import JobMatcher

    query = args.query or "Software Engineer"
    location = args.location or ""

    console.print(Panel.fit(
        f"[bold cyan]AI Resume Agent - Job Search[/bold cyan]\n"
        f"[dim]Query: {query} | Location: {location}[/dim]",
        border_style="cyan",
    ))

    unified, _ = load_profile_and_resume()

    # Search
    console.print(f"\n[bold]Searching job boards...[/bold]")
    scraper = JobScraper()
    jobs = scraper.search(query, location, max_results=MAX_APPLICATIONS_PER_RUN)

    if not jobs:
        console.print("[yellow]No jobs found. Try different keywords.[/yellow]")
        return

    console.print(f"[green]Found {len(jobs)} jobs[/green]")

    # Fetch descriptions for top jobs
    console.print("[bold]Fetching job descriptions...[/bold]")
    for job in jobs[:5]:
        scraper.fetch_description(job)

    # Score and rank
    console.print("[bold]Scoring jobs against your profile...[/bold]\n")
    matcher = JobMatcher(unified)

    job_dicts = [j.to_dict() for j in jobs[:5]]
    ranked = matcher.rank_jobs(
        job_dicts,
        progress_callback=lambda i, t, j: console.print(f"  Scoring {i}/{t}: {j.get('title', '')[:40]}")
    )

    # Display ranked results
    table = Table(title=f"Jobs Ranked for: {query}")
    table.add_column("#", style="dim")
    table.add_column("Score", justify="center")
    table.add_column("Title", max_width=35)
    table.add_column("Company", max_width=20)
    table.add_column("Source", max_width=15)
    table.add_column("Rec", justify="center")

    rec_styles = {"strong_yes": "[green]YES[/green]", "maybe": "[yellow]MAYBE[/yellow]", "skip": "[red]SKIP[/red]"}

    for i, r in enumerate(ranked, 1):
        score = r.get("score", "?")
        rec = r.get("recommendation", "?")
        job = r.get("job", {})
        table.add_row(
            str(i),
            str(score),
            str(job.get("title", ""))[:35],
            str(job.get("company", ""))[:20],
            str(job.get("source", ""))[:15],
            rec_styles.get(rec, rec),
        )

    console.print("\n")
    console.print(table)

    # Save results
    out_path = Path("data/last_search.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(ranked, f, indent=2)
    console.print(f"\n[green]Results saved to {out_path}[/green]")


def cmd_tailor(args):
    """Tailor resume for a specific job."""
    check_deps()
    from tailor import Tailor

    title = args.title or ""
    company = args.company or ""
    desc = args.desc or ""

    if not title or not desc:
        # Interactive mode
        console.print("\n[bold]Enter job details:[/bold]\n")
        title = input("Job Title: ").strip()
        company = input("Company: ").strip()
        console.print("Paste job description (empty line to finish):")
        lines = []
        while True:
            try:
                line = input()
                if line == "":
                    break
                lines.append(line)
            except EOFError:
                break
        desc = "\n".join(lines)

    if not title or not desc:
        console.print("[red]Need at least a title and description.[/red]")
        return

    console.print(Panel.fit(
        f"[bold cyan]AI Resume Agent - Tailoring[/bold cyan]\n"
        f"[dim]{title} @ {company}[/dim]",
        border_style="cyan",
    ))

    unified, _ = load_profile_and_resume()

    job = {"title": title, "company": company, "description": desc}
    tailor_engine = Tailor(unified)

    console.print("\n[bold]Tailoring your resume...[/bold]\n")
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Local LLM generating tailored resume...", total=None)
        result = tailor_engine.tailor_for_job(job)

    # Display tailored result
    tailored = result.get("tailored_resume", {})
    if isinstance(tailored, dict):
        for section, content in tailored.items():
            if section == "keywords_added":
                continue
            if isinstance(content, str):
                console.print(Panel(content[:600], title=section.title(), border_style="dim"))
            elif isinstance(content, list):
                console.print(Panel("\n".join(str(x) for x in content[:10]), title=section.title(), border_style="dim"))

    # Cover letter
    if result.get("cover_letter"):
        console.print(Panel(result["cover_letter"][:800], title="Cover Letter", border_style="blue"))

    # Save
    filepath = tailor_engine.save_result(result)
    console.print(f"\n[green]Saved to {filepath}[/green]")

    # Gap analysis
    gap = result.get("gap_analysis", {})
    if gap and isinstance(gap, dict):
        quick = gap.get("quick_wins", [])
        if quick:
            console.print(f"\n[bold]Quick wins:[/bold] {', '.join(str(x) for x in quick[:5])}")


def cmd_apply(args):
    """Full pipeline: search + tailor + apply to high-match jobs."""
    check_deps()
    from config import MAX_APPLICATIONS_PER_RUN, MIN_MATCH_SCORE
    from job_scraper import JobScraper
    from job_matcher import JobMatcher
    from tailor import Tailor
    from auto_apply import AutoApply

    query = args.query or "Software Engineer"
    location = args.location or ""
    apply_mode = args.apply_mode or "track"

    console.print(Panel.fit(
        f"[bold cyan]AI Resume Agent - Full Auto-Apply[/bold cyan]\n"
        f"[dim]Query: {query} | Mode: {apply_mode}[/dim]",
        border_style="cyan",
    ))

    unified, resume_data = load_profile_and_resume()

    # Search
    console.print("\n[bold]Searching jobs...[/bold]")
    scraper = JobScraper()
    jobs = scraper.search(query, location, max_results=MAX_APPLICATIONS_PER_RUN)

    if not jobs:
        console.print("[yellow]No jobs found.[/yellow]")
        return

    # Fetch descriptions
    console.print("[bold]Fetching descriptions...[/bold]")
    for job in jobs:
        scraper.fetch_description(job)

    # Score
    console.print("[bold]Scoring and ranking...[/bold]")
    matcher = JobMatcher(unified)
    job_dicts = [j.to_dict() for j in jobs]
    ranked = matcher.rank_jobs(
        job_dicts,
        progress_callback=lambda i, t, j: console.print(f"  {i}/{t}: {j.get('title', '')[:40]}")
    )

    # Filter by min score
    high_match = [r for r in ranked if r.get("score", 0) >= MIN_MATCH_SCORE]
    console.print(f"\n[bold]{len(high_match)} jobs match threshold ({MIN_MATCH_SCORE}+)[/bold]\n")

    if not high_match:
        console.print("[yellow]No high-match jobs. Lower MIN_MATCH_SCORE or try different query.[/yellow]")
        return

    # Tailor and apply
    tailor_engine = Tailor(unified)
    applier = AutoApply(mode=apply_mode)

    for i, r in enumerate(high_match, 1):
        job = r.get("job", {})
        score = r.get("score", 0)
        title = job.get("title", "")
        company = job.get("company", "")

        console.print(f"\n[bold]{i}/{len(high_match)}: {title} @ {company} (score: {score})[/bold]")

        # Tailor
        console.print("  Tailoring resume...")
        result = tailor_engine.tailor_for_job(job)
        filepath = tailor_engine.save_result(result)
        console.print(f"  [green]+[/green] Saved: {filepath}")

        # Apply
        apply_result = applier.apply(
            job, score,
            resume_path=Path(resume_data.get("source", "")).absolute().__str__(),
            cover_letter=result.get("cover_letter", ""),
        )
        status = apply_result.get("status", "unknown")
        if status == "applied":
            console.print(f"  [green]+[/green] Applied!")
        elif status == "pending":
            console.print(f"  [yellow]![/yellow] Pending: {apply_result.get('url', '')}")
        elif status == "skipped":
            console.print(f"  [dim]  Skipped (already applied)[/dim]")

    # Stats
    stats = applier.logger.stats()
    console.print(f"\n[bold]Stats:[/bold] {stats}")
    applier.close()


def main():
    parser = argparse.ArgumentParser(
        description="AI Resume Agent (Local LLM)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Modes:
  scan         Scan profiles and show your unified profile
  recommend    Get resume improvement recommendations
  search       Search and rank jobs against your profile
  tailor       Tailor resume for a specific job
  apply        Full pipeline: search + tailor + track/apply

Examples:
  python agent.py scan
  python agent.py recommend
  python agent.py search --query "Python Developer" --location "Remote"
  python agent.py tailor --title "Sr. Engineer" --company "Google" --desc "..."
  python agent.py apply --query "ML Engineer" --location "NYC"
        """,
    )

    parser.add_argument("command", choices=["scan", "recommend", "search", "tailor", "apply"],
                        help="What to do")
    parser.add_argument("--query", "-q", help="Job search query")
    parser.add_argument("--location", "-l", default="", help="Job location")
    parser.add_argument("--title", "-t", help="Job title (for tailor)")
    parser.add_argument("--company", "-c", help="Company name (for tailor)")
    parser.add_argument("--desc", "-d", help="Job description (for tailor)")
    parser.add_argument("--apply-mode", choices=["track", "selenium"], default="track",
                        help="Apply mode: track (log only) or selenium (browser)")

    args = parser.parse_args()

    commands = {
        "scan": cmd_scan,
        "recommend": cmd_recommend,
        "search": cmd_search,
        "tailor": cmd_tailor,
        "apply": cmd_apply,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
