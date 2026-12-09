import json
from pathlib import Path
from src.fetcher import (
    BBC_FEEDS,
    ExtractedArticle,
    extract_article,
    fetch_rss_articles,
    filter_gsat_articles,
)
from src.generator import (
    enrich_vocab_with_gsat,
    generate_worksheet,
    load_learned_vocab,
    save_learned_vocab,
)
from src.notion_exporter import export_combined_to_notion
from concurrent.futures import ThreadPoolExecutor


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


def select_articles() -> list[tuple[str, ExtractedArticle | None]]:
    """Let the user pick one or multiple BBC articles (with word counts) or paste custom URLs."""
    categories = list(BBC_FEEDS.keys())
    print("\n=== English Worksheet Generator ===")
    print("0. Paste custom BBC article URL(s) directly")
    for idx, cat in enumerate(categories, start=1):
        print(f"{idx}. Browse BBC category: {cat}")

    choice = input("\nSelect option(s) (e.g., 1 or 1,2,4): ").strip()
    if choice == "0":
        raw_urls = input("Paste BBC article URL(s) (separate multiple with commas): ").strip()
        urls = [u.strip() for u in raw_urls.replace("\n", ",").split(",") if u.strip()]
        if not urls:
            raise ValueError("No URL provided.")
        return [(u, None) for u in urls]

    tokens = choice.replace(",", " ").split()
    selected_categories: list[str] = []
    for tok in tokens:
        if not tok.isdigit() or not (1 <= int(tok) <= len(categories)):
            raise ValueError(f"Invalid category selection: '{tok}'")
        cat = categories[int(tok) - 1]
        if cat not in selected_categories:
            selected_categories.append(cat)

    if not selected_categories:
        raise ValueError("No categories selected.")

    print(f"\nFetching & filtering GSAT-friendly articles from: {', '.join(selected_categories)}...")
    raw_articles = []
    seen_urls: set[str] = set()
    per_cat_limit = 15 if len(selected_categories) == 1 else 8

    for cat in selected_categories:
        for art in fetch_rss_articles(category=cat, limit=per_cat_limit):
            if art.url not in seen_urls:
                seen_urls.add(art.url)
                raw_articles.append(art)

    recommended = filter_gsat_articles(raw_articles, top_k=5)
    if not recommended:
        raise RuntimeError("No suitable articles found. Try different categories.")

    print("Checking article lengths...")
    prefetched = _prefetch_articles([art.url for art, _ in recommended])

    print("\nRecommended Articles:")
    for idx, (article, reason) in enumerate(recommended, start=1):
        cached = prefetched.get(article.url)
        length_tag = (
            _format_length_tag(len(cached.text.split()))
            if cached
            else "[Length unavailable]"
        )
        print(f"\n{idx}. {article.title}  {length_tag}")
        print(f"   Reason: {reason}")
        print(f"   URL: {article.url}")

    pick = input("\nSelect article number(s) (e.g., 1 or 1,3 for combined worksheet): ").strip()
    pick_tokens = pick.replace(",", " ").split()
    selected: list[tuple[str, ExtractedArticle | None]] = []
    seen_selected: set[str] = set()
    for tok in pick_tokens:
        if not tok.isdigit() or not (1 <= int(tok) <= len(recommended)):
            raise ValueError(f"Invalid article selection: '{tok}'")
        url = recommended[int(tok) - 1][0].url
        if url not in seen_selected:
            seen_selected.add(url)
            selected.append((url, prefetched.get(url)))

    if not selected:
        raise ValueError("No articles selected.")
    return selected


def _parse_vocab_counts(raw_input: str, num_articles: int, default_each: int) -> list[int]:
    """Parse either a single int (applied to all articles) or per-article counts (e.g., '7,3')."""
    if not raw_input:
        return [default_each] * num_articles

    parts = [p.strip() for p in raw_input.replace(",", " ").split() if p.strip()]
    if not all(p.isdigit() and int(p) > 0 for p in parts):
        raise ValueError(f"Invalid vocabulary count input: '{raw_input}'")

    counts = [int(p) for p in parts]
    if len(counts) == 1:
        return counts * num_articles
    if len(counts) != num_articles:
        raise ValueError(
            f"Expected 1 number or {num_articles} comma-separated numbers, got {len(counts)}."
        )
    return counts


def main() -> None:
    selected_articles = select_articles()
    num_articles = len(selected_articles)
    is_multi = num_articles > 1
    default_vocab = 5 if is_multi else 10

    prompt_hint = (
        f"\nTarget vocabulary count (e.g., '5' for all, or '7,3' per article) [default: {default_vocab}]: "
        if is_multi
        else f"\nTarget number of vocabulary items [default: {default_vocab}]: "
    )
    vocab_counts = _parse_vocab_counts(
        input(prompt_hint).strip(),
        num_articles=num_articles,
        default_each=default_vocab,
    )

    excluded_words = set(load_learned_vocab())
    print(f"Excluding {len(excluded_words)} previously learned words...")

    export_items = []
    all_new_words: list[str] = []

    for idx, ((url, cached_article), target_vocab) in enumerate(
        zip(selected_articles, vocab_counts), start=1
    ):
        print(f"\n[{idx}/{num_articles}] Preparing article...")
        extracted = cached_article if cached_article is not None else extract_article(url)
        article_text = extracted.text
        img_count = sum(1 for b in extracted.blocks if b.type == "image")
        print(f"Using {len(article_text.split())} words and {img_count} image(s).")

        print(f"[{idx}/{num_articles}] Generating worksheet ({target_vocab} vocab items)...")
        worksheet = generate_worksheet(
            article_text=article_text,
            target_vocab_count=target_vocab,
            excluded_words=list(excluded_words),
        )
        worksheet = enrich_vocab_with_gsat(worksheet)
        if extracted.title:
            worksheet.article_title = extracted.title

        # Prevent subsequent articles from selecting the same vocabulary words
        current_words = [item.word for item in worksheet.vocab_list]
        all_new_words.extend(current_words)
        excluded_words.update(w.lower() for w in current_words)

        export_items.append((worksheet, article_text, extracted.blocks))

    # Save local JSON backup
    backup_path = Path("data/latest_worksheet.json")
    backup_data = (
        [w.model_dump() for w, _, _ in export_items]
        if is_multi
        else export_items[0][0].model_dump()
    )
    backup_path.write_text(
        json.dumps(backup_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    custom_title: str | None = None
    if is_multi:
        custom_title = input(
            "\nEnter Notion page title (press Enter to leave blank): "
        ).strip()

    print("\nExporting to Notion...")
    notion_url = export_combined_to_notion(export_items, page_title=custom_title)
    print(f"\nSuccess! Notion page created:\n{notion_url}")

    # Human-in-the-loop: only record learned vocab after teacher review
    confirm = input(
        f"\nSave these {len(all_new_words)} words to learned_vocab.json? [y/N]: "
    ).strip().lower()
    if confirm == "y":
        save_learned_vocab(all_new_words)
        print("Saved! These words will be excluded in future worksheets.")
    else:
        print("Skipped saving to learned_vocab.json.")


if __name__ == "__main__":
    main()