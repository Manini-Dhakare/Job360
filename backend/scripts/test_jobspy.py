"""Quick local test script for python-jobspy (read-only, does not modify DB).

Install:
    .\\.venv\\Scripts\\pip.exe install -U python-jobspy

Run (from `backend/`):
    .\\.venv\\Scripts\\python.exe scripts\\test_jobspy.py
"""
from jobspy import scrape_jobs


def main() -> None:
    jobs = scrape_jobs(
        site_name=["indeed", "linkedin", "google"],
        search_term="software engineer",
        location="India",
        results_wanted=10,
        hours_old=72,
        country_indeed="India",
    )
    print(f"\nFetched {len(jobs)} jobs total\n")
    if len(jobs) > 0:
        cols = [c for c in ("site", "company", "title", "location", "job_url") if c in jobs.columns]
        print(jobs[cols].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
