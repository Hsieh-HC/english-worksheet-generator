from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from dataclasses import dataclass

from src.analyzer import analyze_article_difficulty
from src.fetcher import ExtractedArticle, extract_article, fetch_rss_articles, filter_gsat_articles
from src.generator import GenerationResult, generate_worksheet_with_report, enrich_vocab_with_gsat


def _prefetch_articles(urls: list[str]) -> dict[str, ExtractedArticle]:
    """Download and parse multiple articles concurrently so we can display word counts."""
    results: dict[str, ExtractedArticle] = {}

    def _safe_extract(u: str) -> tuple[str, ExtractedArticle | None]:
        try:
            return u, extract_article(u)
        except Exception:
            return u, None

    with ThreadPoolExecutor(max_workers=5) as pool:
        for url, extracted in pool.map(_safe_extract, urls):
            if extracted is not None:
                results[url] = extracted
    return results


def _format_length_tag(word_count: int) -> str:
    """Return a clear length label for quick short vs. long article selection."""
    if word_count < 650:
        tier = "Short"
    elif word_count < 1000:
        tier = "Medium"
    else:
        tier = "Long"
    return f"[{tier} · {word_count:,} words]"


def format_article_badge(extracted: ExtractedArticle) -> str:
    """Combine article length and GSAT difficulty in a shared display label."""
    length = _format_length_tag(len(extracted.text.split()))
    difficulty = analyze_article_difficulty(extracted.text)
    return (f"{length[:-1]} · {difficulty['difficulty']} · "
            f"{difficulty['l4_6_count']} GSAT L4-6]")


def recommend_articles(
    categories: list[str], excluded_urls: set[str] | None = None, top_k: int = 5,
):
    """Recommend up to top_k unique, unseen articles from the requested categories.

    Returns:
        Article, selection reason, and cached extraction tuples. The cached
        extraction is None when downloading or parsing fails.
    """
    raw_articles = []
    seen_urls = set(excluded_urls or ())
    per_cat_limit = 25 if len(categories) == 1 else 12
    for category in categories:
        for article in fetch_rss_articles(category=category, limit=per_cat_limit):
            if article.url not in seen_urls:
                seen_urls.add(article.url)
                raw_articles.append(article)
    if not raw_articles:
        return []
    recommended = filter_gsat_articles(raw_articles, top_k=top_k)
    prefetched = _prefetch_articles([article.url for article, _ in recommended])
    return [(article, reason, prefetched.get(article.url)) for article, reason in recommended]


@dataclass
class BatchItem:
    """Pair an extracted article with its worksheet generation report."""
    article: ExtractedArticle
    result: GenerationResult


def generate_batch(
    selected_articles: list[tuple[str, ExtractedArticle | None]],
    vocab_counts: list[int],
    excluded_words: list[str] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[BatchItem]:
    """Generate worksheets sequentially, excluding vocabulary from earlier results.

    Args:
        selected_articles: URL and optional cached extraction pairs.
        vocab_counts: Requested vocabulary count for each article.
        excluded_words: Previously learned words to exclude.
        progress_callback: Optional callback receiving completed and total counts.

    Returns:
        Article and generation report pairs in selection order.

    Raises:
        ValueError: If article and vocabulary count lists differ in length.
    """
    if len(selected_articles) != len(vocab_counts):
        raise ValueError("Each article must have a vocabulary count")
    excluded = {word.lower() for word in (excluded_words or [])}
    items = []
    for (url, cached), count in zip(selected_articles, vocab_counts):
        article = cached if cached is not None else extract_article(url)
        result = generate_worksheet_with_report(
            article_text=article.text,
            target_vocab_count=count,
            excluded_words=sorted(excluded),
        )
        result.worksheet = enrich_vocab_with_gsat(result.worksheet)
        if article.title:
            result.worksheet.article_title = article.title
        excluded.update(item.word.lower() for item in result.worksheet.vocab_list)
        items.append(BatchItem(article, result))
        if progress_callback is not None:
            progress_callback(len(items), len(selected_articles))
    return items
