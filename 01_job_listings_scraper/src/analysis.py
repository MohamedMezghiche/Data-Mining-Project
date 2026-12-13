
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROCESSED_DIR = (
    PROJECT_ROOT
    / "01_job_listings_scraper"
    / "data"
    / "processed"
)

CLEAN_FILE = PROCESSED_DIR / "jobs_cleaned.csv"


def analyze_jobs():

    if not CLEAN_FILE.exists():
        raise FileNotFoundError(
            "Cleaned dataset not found. Run cleaning.py first."
        )

    df = pd.read_csv(CLEAN_FILE)

    if df.empty:
        print("No jobs available for analysis.")
        return

    print("Starting job market analysis...")

    # Count individual skills
    skills = (
        df["required_skills"]
        .fillna("")
        .str.split(", ")
        .explode()
    )

    skills = skills[skills != ""]

    skill_counts = skills.value_counts()

    jobs_with_skills = (
        df["required_skills"].fillna("") != ""
    ).sum()

    print(
        f"\nJobs with at least one listed skill: "
        f"{jobs_with_skills} of {len(df)} "
        f"({jobs_with_skills / len(df):.0%})"
    )

    # Display the top 10 skills
    print("\nTop 10 demanded skills:")

    print(skill_counts.head(10))

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Save skill frequency results
    skill_counts.rename_axis(
        "skill"
    ).reset_index(
        name="job_count"
    ).to_csv(
        PROCESSED_DIR / "skills_frequency.csv",
        index=False
    )

    # Visualize the most demanded skills
    if not skill_counts.empty:

        top_skills = skill_counts.head(10)

        plt.figure(figsize=(10, 6))

        top_skills.sort_values().plot(
            kind="barh"
        )

        plt.title(
            "Top 10 In-Demand Skills in Europe"
        )

        plt.xlabel(
            "Number of Job Advertisements"
        )

        plt.ylabel("Technical Skills")

        plt.tight_layout()

        plt.savefig(
            PROCESSED_DIR / "top_skills.png"
        )

        # close instead of show, so the script also works
        # without a display (cron, CI, remote machines)
        plt.close()

    else:
        print("No technical skills were identified.")

    # Analyze job locations
    location_counts = (
        df["location"]
        .fillna("Unknown")
        .value_counts()
        .head(10)
    )

    print("\nTop 10 job locations:")
    print(location_counts)

    location_counts.rename_axis(
        "location"
    ).reset_index(
        name="job_count"
    ).to_csv(
        PROCESSED_DIR / "location_frequency.csv",
        index=False
    )

    print("\nAnalysis completed!")


if __name__ == "__main__":

    analyze_jobs()
