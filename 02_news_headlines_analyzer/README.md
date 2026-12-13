# 02 — News Headlines Analyzer

Goal: collect headlines from several permitted news sources, preprocess the
text and analyse word frequencies.

## Data sources

Public RSS feeds (explicitly provided for machine reading) of three
publishers: BBC News (World), The Guardian (World) and Euronews. Feeds are
read with `feedparser`; only the feed entries (headline, date, summary,
link) are collected — not the article bodies.

## Pipeline

| Script | What it does | Output |
|---|---|---|
| `src/news_scraper.py` | Reads the three feeds, drops duplicate URLs | `data/raw/headlines_raw.csv` |
| `src/preprocessing.py` | Drops duplicate headlines, parses the publishers' different date formats into one UTC `published_at`, lower-cases, removes HTML/punctuation/numbers and stopwords (scikit-learn's English list + news-specific words such as *says*, month names, publisher names) | `data/processed/headlines_cleaned.csv` |
| `src/analysis.py` | Counts words overall and per source, draws the top-10 chart | `word_frequency.csv`, `top_words_by_source.csv`, `top_words.png` |

Run from the repository root with the virtual environment active:

```bash
python 02_news_headlines_analyzer/src/news_scraper.py
python 02_news_headlines_analyzer/src/preprocessing.py
python 02_news_headlines_analyzer/src/analysis.py
```

## Results

The most frequent words — *blast, factory, serbia, killed, india,
government* — reflect the main story of that week (an industrial explosion
in Serbia). Per-source top words show the publishers' focus: BBC and The
Guardian lead with the Serbia story and India, Euronews with Rome and
protests.

## Limitations

- An RSS feed only holds the latest 30–50 items, so one run gives a small
  sample; running the scraper daily and appending would build a real
  time series.
- English-language, Western publishers only — a source and language bias.
- Plain word counts ignore phrases and context (*deadly blast* vs *blast*);
  bigrams or topic models would be the next step.
