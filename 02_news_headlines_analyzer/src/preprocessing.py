
import pandas as pd
import re
from pathlib import Path
from bs4 import BeautifulSoup
from html import unescape
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_FILE = (
    PROJECT_ROOT
    / "02_news_headlines_analyzer"
    / "data"
    / "raw"
    / "headlines_raw.csv"
)

PROCESSED_DIR = (
    PROJECT_ROOT
    / "02_news_headlines_analyzer"
    / "data"
    / "processed"
)

# Common English words that we don't need: scikit-learn's standard list
# plus words that are frequent in headlines but carry no topic
# (reporting verbs, month and weekday names, publisher names)
NEWS_STOPWORDS = {
    "says", "said", "say", "new", "amid", "live", "video",
    "watch", "pictures", "review", "bbc", "guardian", "euronews",
    "latest", "news", "bulletin", "know",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "today", "week", "year"
}

STOPWORDS = set(ENGLISH_STOP_WORDS) | NEWS_STOPWORDS


def clean_headline(headline):

    if pd.isna(headline):
        return ""

    # Remove HTML elements
    headline = BeautifulSoup(
        unescape(str(headline)),
        "html.parser"
    ).get_text()

    # Convert text to lowercase
    headline = headline.lower()

    # Remove punctuation and numbers
    headline = re.sub(r"[^a-z\s]", " ", headline)

    # Remove extra spaces
    headline = re.sub(r"\s+", " ", headline)

    return headline.strip()


def remove_stopwords(text):

    words = text.split()

    meaningful_words = [
        word for word in words
        if word not in STOPWORDS and len(word) > 2
    ]

    return meaningful_words


def preprocess_headlines():

    if not RAW_FILE.exists():
        raise FileNotFoundError(
            "Raw headlines not found. Run news_scraper.py first."
        )

    df = pd.read_csv(RAW_FILE)

    if df.empty:
        print("No headlines available.")
        return

    # Remove missing headlines
    df = df.dropna(subset=["headline"])

    # Remove duplicate headlines
    df = df.drop_duplicates(subset=["headline"])

    # Publishers use different date formats (GMT vs +0100 offsets);
    # convert all of them to one UTC timestamp
    df["published_at"] = pd.to_datetime(
        df["published_date"],
        utc=True,
        format="mixed",
        errors="coerce"
    )

    # Clean headline text
    df["cleaned_headline"] = df["headline"].apply(
        clean_headline
    )

    # Remove common words
    df["tokens"] = df["cleaned_headline"].apply(
        remove_stopwords
    )

    # Store words as text in the CSV
    df["tokens"] = df["tokens"].apply(
        lambda words: " ".join(words)
    )

    # Create output directory
    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = (
        PROCESSED_DIR / "headlines_cleaned.csv"
    )

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nHeadline preprocessing completed!")

    print(f"Remaining headlines: {len(df)}")

    print(f"Saved to: {output_file}")

    return df


if __name__ == "__main__":

    preprocess_headlines()
