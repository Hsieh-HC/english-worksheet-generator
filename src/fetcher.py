from dataclasses import dataclass
import feedparser
import trafilatura
from openai import OpenAI
from pydantic import BaseModel, Field

BBC_FEEDS: dict[str, str] = {
    "earth": "https://www.bbc.com/future/feed.rss",  # BBC Future / Future Planet
    "culture": "https://www.bbc.com/culture/feed.rss",
    "travel": "https://www.bbc.com/travel/feed.rss",
    "science": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
    "technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "health": "https://feeds.bbci.co.uk/news/health/rss.xml",
    "art": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
    "business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "world": "https://feeds.bbci.co.uk/news/world/rss.xml",
}

EXCLUDED_URL_PATTERNS = ("/videos/", "/av/", "/live/", "/sounds/", "/iplayer/")

# Deterministic blocklist to quickly drop politics, war, crime, and breaking news
EXCLUDED_KEYWORDS = (
    "election", "president", "prime minister", "parliament", "senate",
    "government", "political", "politics", "tariff", "sanction",
    "war", "military", "army", "killed", "dead", "murder", "police",
    "court", "trial", "arrest", "prison", "protest", "strike",
    "trump", "biden", "putin", "gaza", "ukraine", "israel",
)


@dataclass
class ArticleEntry:
    title: str
    url: str
    published: str
    summary: str


class SelectedArticle(BaseModel):
    index: int = Field(..., description="1-based index of the selected article.")
    reason: str = Field(..., description="Brief reason why it fits Taiwan GSAT reading style.")


class ArticleFilterResult(BaseModel):
    selected: list[SelectedArticle] = Field(
        ..., description="List of articles best suited for high school reading comprehension."
    )


def is_readable_article_url(url: str) -> bool:
    """Filter out BBC video, live-blog, and audio URLs."""
    return bool(url) and not any(pattern in url for pattern in EXCLUDED_URL_PATTERNS)


def is_non_political_topic(title: str, summary: str) -> bool:
    """Fast keyword check to exclude obvious politics, crime, and breaking news."""
    combined = f"{title} {summary}".lower()
    return not any(kw in combined for kw in EXCLUDED_KEYWORDS)


def fetch_rss_articles(
    category: str = "earth",
    limit: int = 15,
    exclude_politics: bool = True,
) -> list[ArticleEntry]:
    """Fetch recent readable BBC articles from the given RSS category."""
    if category not in BBC_FEEDS:
        valid = ", ".join(BBC_FEEDS.keys())
        raise ValueError(f"Unknown category '{category}'. Choose from: {valid}")

    feed = feedparser.parse(BBC_FEEDS[category])
    articles: list[ArticleEntry] = []

    for entry in feed.entries:
        url = entry.get("link", "")
        title = entry.get("title", "").strip()
        summary = entry.get("summary", "").strip()

        if not is_readable_article_url(url):
            continue
        if exclude_politics and not is_non_political_topic(title, summary):
            continue

        articles.append(
            ArticleEntry(
                title=title,
                url=url,
                published=entry.get("published", ""),
                summary=summary,
            )
        )
        if len(articles) >= limit:
            break

    return articles


def filter_gsat_articles(
    articles: list[ArticleEntry],
    top_k: int = 5,
    model: str = "gemma4:e4b",
) -> list[tuple[ArticleEntry, str]]:
    """Use local Ollama to pick evergreen, GSAT-style informative articles."""
    if not articles:
        return []

    client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

    catalog = "\n".join(
        f"{idx}. Title: {a.title}\n   Summary: {a.summary}"
        for idx, a in enumerate(articles, start=1)
    )

    system_prompt = (
        "You are an English teacher in Taiwan selecting BBC articles for 11th-grade students "
        "preparing for the GSAT (學測) reading comprehension exam.\n"
        "STRICTLY REJECT articles about: politics, elections, wars, crimes, specific politicians/celebrities, "
        "or short-term national breaking news.\n"
        "PREFER evergreen, informative articles about: science, nature, psychology, culture, history, "
        "technology trends, architecture, travel, or human behavior."
    )

    user_prompt = (
        f"From the list below, select up to {top_k} articles that are best suited for a GSAT-style "
        f"English reading worksheet.\n\n{catalog}"
    )

    completion = client.beta.chat.completions.parse(
        model=model,
        temperature=0.1,
        reasoning_effort="none",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format=ArticleFilterResult,
    )

    parsed = completion.choices[0].message.parsed
    if not parsed:
        return [(a, "Default selection") for a in articles[:top_k]]

    results: list[tuple[ArticleEntry, str]] = []
    for item in parsed.selected:
        if 1 <= item.index <= len(articles):
            results.append((articles[item.index - 1], item.reason))
    return results


def extract_article_text(url: str, min_words: int = 150) -> str:
    """Download a BBC article URL and extract clean main body text."""
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise RuntimeError(f"Failed to download URL: {url}")

    text = trafilatura.extract(
        downloaded,
        include_comments=False,
        include_tables=False,
    )
    if not text or len(text.split()) < min_words:
        raise ValueError(
            f"Extracted text is empty or too short (< {min_words} words) for URL: {url}"
        )

    return text.strip()


if __name__ == "__main__":
    print("Fetching & filtering GSAT-friendly BBC articles (category: earth)...\n")
    raw_items = fetch_rss_articles(category="earth", limit=15)
    recommended = filter_gsat_articles(raw_items, top_k=5)

    for idx, (item, reason) in enumerate(recommended, start=1):
        print(f"{idx}. {item.title}")
        print(f"   Reason: {reason}")
        print(f"   URL: {item.url}\n")