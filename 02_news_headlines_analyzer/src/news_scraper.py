
import feedparser
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = (
    PROJECT_ROOT
    / "02_news_headlines_analyzer"
    / "data"
    / "raw"
)

# RSS feeds from different news websites
NEWS_SOURCES = {
    "BBC News": "https://feeds.bbci.co.uk/news/world/rss.xml",

    "The Guardian": "https://www.theguardian.com/world/rss",

    "Euronews": "https://www.euronews.com/rss"
}


def scrape_headlines():

    all_headlines = []

    for source, url in NEWS_SOURCES.items():

        print(f"Collecting headlines from {source}...")

        feed = feedparser.parse(url)

        if feed.bozo and not feed.entries:
            print(f"Could not read {source} feed.")
            continue

        for article in feed.entries:

            published = article.get("published", "")

            all_headlines.append({

                "source": source,

                "headline": article.get("title", ""),

                "published_date": published,

                "summary": article.get("summary", ""),

                "article_url": article.get("link", "")

            })

    return all_headlines


def save_headlines(headlines):

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(headlines)

    if not df.empty:
        df = df.drop_duplicates(
            subset=["article_url"]
        )

    output_file = RAW_DIR / "headlines_raw.csv"

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print(f"\nTotal headlines collected: {len(df)}")

    print(f"Saved to: {output_file}")

    return df


if __name__ == "__main__":

    headlines = scrape_headlines()

    df = save_headlines(headlines)

    print("\nHeadlines preview:")
    print(df[["source", "headline"]].head(10))
