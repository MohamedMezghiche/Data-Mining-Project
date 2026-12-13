
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
import time

# Project directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = (
    PROJECT_ROOT
    / "01_job_listings_scraper"
    / "data"
    / "raw"
)

# European job listings API
API_URL = "https://www.arbeitnow.com/api/job-board-api"


def scrape_jobs(max_pages=3):

    all_jobs = []

    for page in range(1, max_pages + 1):

        print(f"Collecting European jobs - page {page}")

        response = requests.get(
            API_URL,
            params={"page": page},
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        jobs = data.get("data", [])

        if not jobs:
            break

        for job in jobs:

            created_at = job.get("created_at")

            date_posted = None

            if created_at:
                date_posted = datetime.fromtimestamp(
                    created_at,
                    tz=timezone.utc
                ).isoformat()

            all_jobs.append({

                "job_id": job.get("slug"),

                "job_title": job.get("title"),

                "company": job.get("company_name"),

                "location": job.get("location"),

                "description": job.get("description"),

                "required_skills": ", ".join(
                    job.get("tags", [])
                ),

                "job_types": ", ".join(
                    job.get("job_types", [])
                ),

                "remote": job.get("remote"),

                "date_posted": date_posted,

                "job_url": job.get("url")

            })

        time.sleep(1)

    return all_jobs


def save_jobs(jobs):

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(jobs)

    output_file = RAW_DIR / "jobs_raw.csv"

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print(f"\nTotal jobs collected: {len(df)}")

    print(f"Dataset saved to: {output_file}")

    return df


if __name__ == "__main__":

    jobs = scrape_jobs(max_pages=3)

    if jobs:
        df = save_jobs(jobs)

        print("\nDataset preview:")
        print(df.head())

    else:
        print("No job advertisements were collected.")
