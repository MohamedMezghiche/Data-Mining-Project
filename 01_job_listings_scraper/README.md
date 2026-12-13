# 01 — Web Scraping of Job Listings

Goal: collect job titles, companies, locations and required skills from a
permitted public source, then analyse in-demand skills with Pandas.

## Data source

[Arbeitnow Job Board API](https://www.arbeitnow.com/api/job-board-api) — a
free, public JSON API (no key, no login) listing European, mostly German,
job advertisements. Using an official API instead of scraping HTML keeps the
collection within the site's terms and avoids rate-limit problems.

## Pipeline

| Script | What it does | Output |
|---|---|---|
| `src/scraper.py` | Fetches 3 API pages (1 s pause between requests) | `data/raw/jobs_raw.csv` |
| `src/cleaning.py` | Drops duplicates (`job_id`) and rows without title/company, strips HTML from text fields, keeps the API's own `api_tags`, extracts technical skills from the description with word-boundary regex | `data/processed/jobs_cleaned.csv` |
| `src/analysis.py` | Counts skills and locations, draws the top-10 chart | `skills_frequency.csv`, `location_frequency.csv`, `top_skills.png` |

Run from the repository root with the virtual environment active:

```bash
python 01_job_listings_scraper/src/scraper.py
python 01_job_listings_scraper/src/cleaning.py
python 01_job_listings_scraper/src/analysis.py
```

## Results

Python (144 ads), AWS (80), SQL (66), Kubernetes (63), Excel (58) and
Machine Learning (56) are the most frequently mentioned skills; London,
Berlin and Paris are the most common locations.

## Limitations

- Skills are found by keyword matching against a list of 23 technical
  terms, so a mention is not a confirmed requirement, and only 38 % of the
  advertisements contain any of these terms (many ads are non-technical
  or written in German).
- The API has a strong German/European focus; results do not describe the
  global job market.
- One collection run: the dataset is a snapshot, not a time series.
