
import pandas as pd
import re
from pathlib import Path
from bs4 import BeautifulSoup
from html import unescape

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = (
    PROJECT_ROOT
    / "01_job_listings_scraper"
    / "data"
)

RAW_FILE = DATA_DIR / "raw" / "jobs_raw.csv"

PROCESSED_DIR = DATA_DIR / "processed"

# Technical skills to identify
SKILLS = [
    "Python",
    "SQL",
    "Excel",
    "Java",
    "JavaScript",
    "TypeScript",
    "C++",
    "C#",
    "Power BI",
    "Tableau",
    "Pandas",
    "NumPy",
    "Machine Learning",
    "Deep Learning",
    "AWS",
    "Azure",
    "Docker",
    "Kubernetes",
    "Git",
    "TensorFlow",
    "PyTorch",
    "Spark",
    "Linux"
]


def clean_text(text):

    if pd.isna(text):
        return ""

    text = unescape(str(text))

    text = BeautifulSoup(
        text,
        "html.parser"
    ).get_text(separator=" ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_skills(description):

    text = description.lower()

    found_skills = []

    for skill in SKILLS:

        pattern = (
            r"(?<![a-z0-9])"
            + re.escape(skill.lower())
            + r"(?![a-z0-9])"
        )

        if re.search(pattern, text):

            found_skills.append(skill)

    return ", ".join(found_skills)


def clean_jobs():

    if not RAW_FILE.exists():
        raise FileNotFoundError(
            "Raw dataset not found. Run scraper.py first."
        )

    df = pd.read_csv(RAW_FILE)

    if df.empty:
        print("The raw dataset is empty.")
        return

    print("Starting data cleaning...")

    # Remove duplicate advertisements
    df = df.drop_duplicates(
        subset=["job_id"],
        keep="first"
    )

    # Remove jobs without titles
    df = df.dropna(subset=["job_title"])

    # Clean text columns
    text_columns = [
        "job_title",
        "company",
        "location",
        "description"
    ]

    for column in text_columns:

        df[column] = df[column].apply(clean_text)

    # Remove records without company names
    df = df[df["company"] != ""]

    # Keep the tags provided by the API under their own name, so that
    # they are not overwritten by the skills extracted below
    df = df.rename(columns={"required_skills": "api_tags"})

    # Extract skills from job descriptions
    df["required_skills"] = df["description"].apply(
        extract_skills
    )

    skill_coverage = (df["required_skills"] != "").mean()

    print(
        f"Jobs with at least one listed skill: "
        f"{skill_coverage:.0%} (the skill list is technical only)"
    )

    # Save processed dataset
    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = (
        PROCESSED_DIR / "jobs_cleaned.csv"
    )

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nData cleaning completed!")

    print(f"Remaining jobs: {len(df)}")

    print(f"Saved to: {output_file}")

    return df


if __name__ == "__main__":

    clean_jobs()
