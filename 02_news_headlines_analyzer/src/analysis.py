
import pandas as pd
import matplotlib.pyplot as plt
from collections import Counter
from pathlib import Path

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROCESSED_DIR = (
    PROJECT_ROOT
    / "02_news_headlines_analyzer"
    / "data"
    / "processed"
)

CLEAN_FILE = (
    PROCESSED_DIR / "headlines_cleaned.csv"
)


def analyze_headlines():

    if not CLEAN_FILE.exists():
        raise FileNotFoundError(
            "Cleaned headlines not found. "
            "Run preprocessing.py first."
        )

    df = pd.read_csv(CLEAN_FILE)

    if df.empty:
        print("No headlines available for analysis.")
        return

    print("Starting news headline analysis...")

    # Collect all meaningful words
    all_words = []

    for headline in df["tokens"].fillna(""):

        words = headline.split()

        all_words.extend(words)

    # Count word frequencies
    word_counts = Counter(all_words)

    frequency_df = pd.DataFrame(
        word_counts.most_common(),
        columns=["word", "frequency"]
    )

    print("\nTop 10 most frequent words:")

    print(frequency_df.head(10))

    # Save word frequencies
    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    frequency_df.to_csv(
        PROCESSED_DIR / "word_frequency.csv",
        index=False
    )

    # Create visualization
    if not frequency_df.empty:

        top_words = frequency_df.head(10)

        plt.figure(figsize=(10, 6))

        plt.barh(
            top_words["word"][::-1],
            top_words["frequency"][::-1]
        )

        plt.title("Top 10 Most Frequent Words in News Headlines")

        plt.xlabel("Frequency")

        plt.ylabel("Words")

        plt.tight_layout()

        plt.savefig(
            PROCESSED_DIR / "top_words.png"
        )

        # close instead of show, so the script also works
        # without a display (cron, CI, remote machines)
        plt.close()

    else:
        print("No meaningful words were found.")

    # Compare headlines by source
    source_counts = df["source"].value_counts()

    print("\nHeadlines collected by source:")

    print(source_counts)

    # Top words per source: shows how the publishers differ
    rows = []

    for source, group in df.groupby("source"):

        source_words = Counter(
            " ".join(group["tokens"].fillna("")).split()
        )

        for rank, (word, freq) in enumerate(
            source_words.most_common(5), start=1
        ):
            rows.append({
                "source": source,
                "rank": rank,
                "word": word,
                "frequency": freq
            })

    by_source = pd.DataFrame(rows)

    by_source.to_csv(
        PROCESSED_DIR / "top_words_by_source.csv",
        index=False
    )

    print("\nTop 5 words per source:")

    print(
        by_source.pivot(
            index="rank", columns="source", values="word"
        )
    )

    # Date range covered by the feeds
    if "published_at" in df.columns:

        published = pd.to_datetime(
            df["published_at"], utc=True, errors="coerce"
        )

        print(
            f"\nPublication dates: {published.min():%Y-%m-%d %H:%M} "
            f"to {published.max():%Y-%m-%d %H:%M} UTC"
        )

    print("\nAnalysis completed!")


if __name__ == "__main__":

    analyze_headlines()
